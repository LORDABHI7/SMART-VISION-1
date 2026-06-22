from fastapi import FastAPI, UploadFile, File, Form, HTTPException
import cv2
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse, JSONResponse
from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel
import uuid
import os
import shutil
import json
import csv
import io
from datetime import datetime
import openpyxl
from openpyxl.styles import Font, Alignment, PatternFill, Border, Side
from openpyxl.utils import get_column_letter

from analyzer import get_video_metadata, detect_calibration_markings, track_bubble, check_codec_support, transcode_video_to_h264
from report_generator import generate_pdf_report

app = FastAPI(title="Smart Vision Flow Rate Analyzer API")

@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request, exc):
    print("VALIDATION ERROR:", exc.errors())
    return JSONResponse(
        status_code=422,
        content={"detail": exc.errors(), "body": exc.body}
    )

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
UPLOAD_DIR = os.path.join(DATA_DIR, "uploads")
PROCESSED_DIR = os.path.join(DATA_DIR, "processed")

os.makedirs(UPLOAD_DIR, exist_ok=True)
os.makedirs(PROCESSED_DIR, exist_ok=True)

sessions = {}

class CalibrationPoint(BaseModel):
    y: int
    volume: float

class AnalyzeRequest(BaseModel):
    video_id: str
    calibration_points: list[CalibrationPoint]

class TranscodeRequest(BaseModel):
    video_id: str

class PDFReportRequest(BaseModel):
    video_id: str
    metadata: dict
    results: dict
    calibration_points: list[CalibrationPoint]
    chart_images: dict[str, str | None] | None = None

@app.post("/api/upload")
async def upload_video(file: UploadFile = File(...)):
    ext = os.path.splitext(file.filename)[1].lower()
    if ext not in [".mp4", ".mov", ".avi"]:
        raise HTTPException(status_code=400, detail="Unsupported video format. Upload MP4, MOV, or AVI.")
        
    video_id = str(uuid.uuid4())
    filename = f"{video_id}{ext}"
    video_path = os.path.join(UPLOAD_DIR, filename)
    
    try:
        with open(video_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to save video: {str(e)}")
        
    try:
        metadata = get_video_metadata(video_path)
        metadata["filename"] = file.filename
    except Exception as e:
        if os.path.exists(video_path):
            os.remove(video_path)
        raise HTTPException(status_code=400, detail=f"Preview Generation Failed: Failed to read video file metadata. {str(e)}")
        
    is_supported, codec_name = check_codec_support(video_path)
    
    if not is_supported:
        sessions[video_id] = {
            "video_path": video_path,
            "metadata": metadata,
            "calibration_points": [],
            "results": None,
            "measurements": None,
            "codec_supported": False
        }
        return {
            "status": "transcoding_required",
            "video_id": video_id,
            "codec": codec_name,
            "message": "Video codec unsupported. Converting automatically."
        }
        
    try:
        detected_markings = detect_calibration_markings(video_path)
    except Exception:
        detected_markings = []
        
    sessions[video_id] = {
        "video_path": video_path,
        "metadata": metadata,
        "calibration_points": detected_markings,
        "results": None,
        "measurements": None,
        "codec_supported": True
    }
    
    return {
        "status": "success",
        "video_id": video_id,
        "metadata": metadata,
        "detected_markings": detected_markings
    }

@app.post("/api/transcode")
async def transcode_video(request: TranscodeRequest):
    video_id = request.video_id
    if video_id not in sessions:
        raise HTTPException(status_code=404, detail="Video session not found.")
        
    session = sessions[video_id]
    input_path = session["video_path"]
    
    base_path, ext = os.path.splitext(input_path)
    output_path = f"{base_path}_transcoded.mp4"
    
    success = transcode_video_to_h264(input_path, output_path)
    if not success:
        if os.path.exists(output_path):
            try:
                os.remove(output_path)
            except Exception:
                pass
        raise HTTPException(status_code=400, detail="Video Codec Unsupported: Transcoding failed. The video file is corrupt or unreadable.")
        
    try:
        if os.path.exists(input_path):
            os.remove(input_path)
        final_path = f"{base_path}.mp4"
        if os.path.exists(final_path):
            os.remove(final_path)
        os.rename(output_path, final_path)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to finalize transcoded file: {str(e)}")
        
    try:
        metadata = get_video_metadata(final_path)
        metadata["filename"] = session["metadata"].get("filename", "video.mp4")
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Preview Generation Failed: Failed to extract transcoded video metadata. {str(e)}")
        
    try:
        detected_markings = detect_calibration_markings(final_path)
    except Exception:
        detected_markings = []
        
    session["video_path"] = final_path
    session["metadata"] = metadata
    session["calibration_points"] = detected_markings
    session["codec_supported"] = True
    
    return {
        "status": "success",
        "video_id": video_id,
        "metadata": metadata,
        "detected_markings": detected_markings
    }

@app.post("/api/analyze")
async def analyze_video(request: AnalyzeRequest):
    video_id = request.video_id
    if video_id not in sessions:
        raise HTTPException(status_code=404, detail="Video session not found.")
        
    session = sessions[video_id]
    video_path = session["video_path"]
    
    if not os.path.exists(video_path):
        raise HTTPException(status_code=400, detail="Preview Generation Failed: Video file not found on disk.")
        
    try:
        cap = cv2.VideoCapture(video_path)
        if not cap.isOpened():
            raise HTTPException(status_code=400, detail="Frame Extraction Failed: Could not open video file.")
        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        cap.release()
        if total_frames <= 0:
            raise HTTPException(status_code=400, detail="Frame Extraction Failed: Video has no readable frames.")
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Frame Extraction Failed: {str(e)}")
        
    if len(request.calibration_points) < 2:
        raise HTTPException(status_code=400, detail="Calibration Missing: Please calibrate at least two vertical points (bottom and top).")
        
    width = session["metadata"].get("width", 0)
    if width <= 0:
        raise HTTPException(status_code=400, detail="ROI Selection Failed: Invalid video dimensions.")
        
    cal_pts = [{"y": pt.y, "volume": pt.volume} for pt in request.calibration_points]
    
    progress_path = os.path.join(PROCESSED_DIR, f"progress_{video_id}.json")
    try:
        with open(progress_path, "w") as f:
            json.dump({"progress": 0.0}, f)
        analysis = track_bubble(video_path, cal_pts, output_processed_path=None)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Analysis Failed: {str(e)}")
    finally:
        if os.path.exists(progress_path):
            try:
                os.remove(progress_path)
            except Exception:
                pass
        
        # Delete original uploaded video after analysis has completed (unless it is the sample video)
        if video_id != "sample" and os.path.exists(video_path):
            try:
                os.remove(video_path)
            except Exception:
                pass
        
    session["calibration_points"] = cal_pts
    session["results"] = analysis["results"]
    session["measurements"] = analysis["measurements"]
    session["processed_path"] = None
    
    validation = validate_flow_rate_pipeline(
        session["metadata"],
        cal_pts,
        analysis["measurements"],
        analysis["results"]
    )
    session["results"]["validation_status"] = validation
    
    return {
        "results": session["results"],
        "measurements": analysis["measurements"]
    }

@app.get("/api/progress/{video_id}")
async def get_progress(video_id: str):
    progress_path = os.path.join(PROCESSED_DIR, f"progress_{video_id}.json")
    if os.path.exists(progress_path):
        try:
            with open(progress_path, "r") as f:
                return json.load(f)
        except Exception:
            pass
    return {"progress": 0.0}

@app.post("/api/load-sample")
async def load_sample():
    video_id = "sample"
    video_path = os.path.join(DATA_DIR, "sample_bubble_meter.mp4")
    
    if not os.path.exists(video_path):
        try:
            from generate_sample_video import generate_video
            generate_video(video_path)
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"Failed to generate sample video: {str(e)}")
        
    try:
        metadata = get_video_metadata(video_path)
        metadata["filename"] = "sample_bubble_meter.mp4"
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to read sample video: {str(e)}")
        
    try:
        detected_markings = detect_calibration_markings(video_path)
    except Exception:
        detected_markings = []
        
    try:
        analysis = track_bubble(video_path, detected_markings)
        results = analysis["results"]
        measurements = analysis["measurements"]
    except Exception:
        results = None
        measurements = None
        
    if results is not None:
        validation = validate_flow_rate_pipeline(metadata, detected_markings, measurements, results)
        results["validation_status"] = validation

    sessions[video_id] = {
        "video_path": video_path,
        "metadata": metadata,
        "calibration_points": detected_markings,
        "results": results,
        "measurements": measurements
    }
    
    return {
        "video_id": video_id,
        "metadata": metadata,
        "detected_markings": detected_markings,
        "results": results,
        "measurements": measurements
    }

@app.get("/api/video/frame/{video_id}")
async def get_video_frame(video_id: str, frame: int = 0):
    import cv2
    if video_id not in sessions:
        raise HTTPException(status_code=404, detail="Video session not found.")
    video_path = sessions[video_id]["video_path"]
    
    if not os.path.exists(video_path):
        raise HTTPException(status_code=404, detail="Video file has been deleted after analysis to save space.")
        
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        raise HTTPException(status_code=500, detail="Could not open video source.")
        
    cap.set(cv2.CAP_PROP_POS_FRAMES, frame)
    ret, img = cap.read()
    cap.release()
    
    if not ret:
        raise HTTPException(status_code=404, detail="Frame index out of bounds.")
        
    ret_code, jpeg = cv2.imencode('.jpg', img)
    if not ret_code:
        raise HTTPException(status_code=500, detail="Failed to encode frame as JPEG.")
        
    return StreamingResponse(io.BytesIO(jpeg.tobytes()), media_type="image/jpeg")

@app.get("/api/video/original/{video_id}")
async def get_original_video(video_id: str):
    if video_id not in sessions:
        raise HTTPException(status_code=404, detail="Video session not found.")
    video_path = sessions[video_id]["video_path"]
    
    if not os.path.exists(video_path):
        raise HTTPException(status_code=404, detail="Original video file has been deleted after analysis to save space.")
        
    return FileResponse(video_path, media_type="video/mp4")

@app.get("/api/video/processed/{video_id}")
async def get_processed_video(video_id: str):
    raise HTTPException(status_code=404, detail="Processed videos are not saved to save disk space.")

@app.post("/api/export/pdf")
async def export_pdf(request: PDFReportRequest):
    try:
        cal_pts = [{"y": pt.y, "volume": pt.volume} for pt in request.calibration_points]
        pdf_bytes = generate_pdf_report(
            metadata=request.metadata,
            results=request.results,
            calibration_points=cal_pts,
            chart_images=request.chart_images
        )
        
        filename = f"Flow_Rate_Report_{request.video_id[:8]}.pdf"
        
        return StreamingResponse(
            io.BytesIO(pdf_bytes),
            media_type="application/pdf",
            headers={"Content-Disposition": f"attachment; filename={filename}"}
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to generate PDF report: {str(e)}")

def validate_flow_rate_pipeline(metadata, calibration_points, measurements, results):
    import numpy as np
    warnings = []
    errors = []
    stages = {
        "calibration": "PASS",
        "bubble_tracking": "PASS",
        "regression_fitting": "PASS",
        "unit_conversion": "PASS"
    }

    if not calibration_points or len(calibration_points) < 2:
        errors.append("At least two calibration points are required.")
        stages["calibration"] = "FAIL"
    else:
        sorted_pts = sorted(calibration_points, key=lambda x: x["volume"])
        for i in range(1, len(sorted_pts)):
            if sorted_pts[i]["y"] >= sorted_pts[i-1]["y"]:
                errors.append("Calibration mismatch: Higher volume points must be located higher in the video (lower pixel Y).")
                stages["calibration"] = "FAIL"
                break
            if sorted_pts[i]["volume"] == sorted_pts[i-1]["volume"]:
                errors.append("Calibration mismatch: Multiple points cannot have the same volume.")
                stages["calibration"] = "FAIL"
                break

    fps = metadata.get("fps", 30.0)
    total_frames = metadata.get("total_frames", 0)
    duration = metadata.get("duration", 0.0)
    if fps <= 0:
        errors.append("Invalid frame rate detected.")
        stages["bubble_tracking"] = "FAIL"
    if duration > 0 and total_frames > 0 and abs(duration - (total_frames / fps)) > 0.1:
        warnings.append("Video duration and frame count mismatch.")
        stages["bubble_tracking"] = "WARN"

    bubbles = results.get("bubbles", [])
    if results.get("status") in ["Bubble Not Detected", "Bubble Tracking Lost"] or not bubbles:
        stages["bubble_tracking"] = "FAIL"
    else:
        cal_volumes = [p["volume"] for p in calibration_points]
        min_cal_vol = min(cal_volumes) if cal_volumes else 0.0
        max_cal_vol = max(cal_volumes) if cal_volumes else 500.0

        for m in measurements:
            if m.get("detected") and m.get("y_position") is not None and m.get("volume") is not None:
                vol = m["volume"]
                if vol < min_cal_vol - 10.0 or vol > max_cal_vol + 10.0:
                    errors.append(f"Volume calculation error: Tracked bubble volume {vol} mL is out of calibration range [{min_cal_vol}, {max_cal_vol}].")
                    stages["bubble_tracking"] = "FAIL"
                    break

    if bubbles:
        for b in bubbles:
            r_sq = b.get("r_squared", 0.0)
            if r_sq < 0.90:
                warnings.append(f"Low tracking confidence (R² = {r_sq:.4f}) for Bubble #{b['id']}. The flow rate might be erratic or the bubble was tracked incorrectly.")
                stages["regression_fitting"] = "WARN"

    if bubbles:
        for b in bubbles:
            ml_s = b.get("flow_rate_ml_s", 0.0)
            lpm = b.get("flow_rate_lpm", 0.0)
            expected_lpm = ml_s * 0.06
            if abs(lpm - expected_lpm) > 0.01:
                errors.append(f"Unit conversion error in Bubble #{b['id']}: Calculated LPM {lpm} does not match expected {expected_lpm:.4f} (mL/s * 0.06).")
                stages["unit_conversion"] = "FAIL"

        for b in bubbles:
            b_id = b["id"]
            b_measurements = [m for m in measurements if m.get("bubble_id") == b_id and m.get("detected")]
            if len(b_measurements) >= 2:
                sorted_bm = sorted(b_measurements, key=lambda x: x["timestamp"])
                v_start = sorted_bm[0]["volume"]
                v_end = sorted_bm[-1]["volume"]
                t_start = sorted_bm[0]["timestamp"]
                t_end = sorted_bm[-1]["timestamp"]
                
                vol_diff = abs(v_end - v_start)
                time_diff = abs(t_end - t_start)
                
                if time_diff > 0:
                    physical_flow_rate_lpm = (vol_diff * 60) / (time_diff * 1000)
                    regression_flow_rate_lpm = b["flow_rate_lpm"]
                    if abs(physical_flow_rate_lpm - regression_flow_rate_lpm) / max(0.001, regression_flow_rate_lpm) > 0.10:
                        warnings.append(f"Linearity warning for Bubble #{b_id}: Linear regression flow rate ({regression_flow_rate_lpm:.4f} LPM) differs from physical start-to-end average ({physical_flow_rate_lpm:.4f} LPM) by >10%.")
                        if stages["regression_fitting"] == "PASS":
                            stages["regression_fitting"] = "WARN"

        overall_lpm = results.get("flow_rate_lpm", 0.0)
        expected_overall_lpm = np.mean([b["flow_rate_lpm"] for b in bubbles])
        if abs(overall_lpm - expected_overall_lpm) > 0.01:
            errors.append(f"Inconsistency in final flow rate result: Overall flow rate ({overall_lpm:.4f} LPM) does not match the average of individual bubble runs ({expected_overall_lpm:.4f} LPM).")
            stages["unit_conversion"] = "FAIL"

    is_valid = len(errors) == 0

    return {
        "is_valid": is_valid,
        "errors": errors,
        "warnings": warnings,
        "stages": stages
    }

def calculate_lab_sheet_data(measurements, calibration_points):
    pts = sorted(calibration_points, key=lambda x: x["volume"])
    if len(pts) < 2:
        return []
    
    from collections import defaultdict
    bubble_groups = defaultdict(list)
    for m in measurements:
        if m.get("detected") and m.get("y_position") is not None:
            b_id = m.get("bubble_id", 1)
            bubble_groups[b_id].append(m)
            
    rows = []
    trial_counter = 1
    
    for bubble_id, valid_m in sorted(bubble_groups.items()):
        if len(valid_m) < 5:
            continue
            
        valid_m = sorted(valid_m, key=lambda x: x["timestamp"])
        
        crossing_times = {}
        for pt in pts:
            target_y = pt["y"]
            crossing_time = None
            for i in range(len(valid_m)):
                m = valid_m[i]
                if m["y_position"] <= target_y:
                    if i > 0:
                        m_prev = valid_m[i-1]
                        y_prev = m_prev["y_position"]
                        y_curr = m["y_position"]
                        t_prev = m_prev["timestamp"]
                        t_curr = m["timestamp"]
                        if y_prev != y_curr:
                            crossing_time = t_prev + (target_y - y_prev) * (t_curr - t_prev) / (y_curr - y_prev)
                        else:
                            crossing_time = t_curr
                    else:
                        crossing_time = m["timestamp"]
                    break
            if crossing_time is not None:
                crossing_times[pt["volume"]] = crossing_time
                
        for idx, (p_start, p_end) in enumerate(zip(pts[:-1], pts[1:])):
            t_start = crossing_times.get(p_start["volume"])
            t_end = crossing_times.get(p_end["volume"])
            
            if t_start is not None and t_end is not None and t_start != t_end:
                vol_diff = abs(p_end["volume"] - p_start["volume"])
                time_diff = abs(t_end - t_start)
                flow_rate_ml_s = vol_diff / time_diff
                flow_rate_ml_min = flow_rate_ml_s * 60.0
                
                rows.append({
                    "trial": trial_counter,
                    "bubble_id": bubble_id,
                    "start": p_start["volume"],
                    "end": p_end["volume"],
                    "volume": vol_diff,
                    "time": round(time_diff, 3),
                    "flow_rate_ml_min": round(flow_rate_ml_min, 4),
                    "flow_rate_ml_s": round(flow_rate_ml_s, 4)
                })
                trial_counter += 1
    return rows

@app.get("/api/export/xlsx/{video_id}")
async def export_xlsx(video_id: str):
    if video_id not in sessions or sessions[video_id]["measurements"] is None:
        if video_id == "sample":
            video_path = os.path.join(DATA_DIR, "sample_bubble_meter.mp4")
            if not os.path.exists(video_path):
                from generate_sample_video import generate_video
                generate_video(video_path)
            detected_markings = detect_calibration_markings(video_path)
            analysis = track_bubble(video_path, detected_markings)
            sessions[video_id] = {
                "video_path": video_path,
                "metadata": get_video_metadata(video_path),
                "calibration_points": detected_markings,
                "results": analysis["results"],
                "measurements": analysis["measurements"]
            }
        else:
            possible_exts = [".mp4", ".mov", ".avi"]
            video_path = None
            for ext in possible_exts:
                path = os.path.join(UPLOAD_DIR, f"{video_id}{ext}")
                if os.path.exists(path):
                    video_path = path
                    break
            
            if video_path:
                metadata = get_video_metadata(video_path)
                detected_markings = detect_calibration_markings(video_path)
                analysis = track_bubble(video_path, detected_markings)
                sessions[video_id] = {
                    "video_path": video_path,
                    "metadata": metadata,
                    "calibration_points": detected_markings,
                    "results": analysis["results"],
                    "measurements": analysis["measurements"]
                }
            else:
                raise HTTPException(status_code=404, detail="Tracking data not found for this video session.")
        
    session = sessions[video_id]
    measurements = session["measurements"]
    calibration_points = session.get("calibration_points", [])
    
    trials = calculate_lab_sheet_data(measurements, calibration_points)
    
    if trials:
        num_trials = len(trials)
        avg_time = sum(t["time"] for t in trials) / num_trials
        if session.get("results") and "flow_rate_lpm" in session["results"]:
            avg_flow_l_min = session["results"]["flow_rate_lpm"]
        else:
            avg_flow_l_min = sum((t["volume"] / t["time"]) * 0.06 for t in trials) / num_trials
    else:
        avg_time = 0.0
        avg_flow_l_min = 0.0


    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Lab Observation Sheet"
    
    ws.views.sheetView[0].showGridLines = True
    
    font_family = "Segoe UI"
    title_font = Font(name=font_family, size=16, bold=True, color="1E3A8A")
    meta_font = Font(name=font_family, size=10, bold=False, color="475569")
    header_font = Font(name=font_family, size=11, bold=True, color="FFFFFF")
    cell_font = Font(name=font_family, size=11, bold=False)
    bold_cell_font = Font(name=font_family, size=11, bold=True)
    
    header_fill = PatternFill(start_color="1E3A8A", end_color="1E3A8A", fill_type="solid")
    zebra_fill = PatternFill(start_color="F8FAFC", end_color="F8FAFC", fill_type="solid")
    accent_fill = PatternFill(start_color="EFF6FF", end_color="EFF6FF", fill_type="solid")
    
    align_center = Alignment(horizontal="center", vertical="center")
    align_left = Alignment(horizontal="left", vertical="center")
    align_right = Alignment(horizontal="right", vertical="center")
    
    thin_border_side = Side(border_style="thin", color="CBD5E1")
    thin_border = Border(left=thin_border_side, right=thin_border_side, top=thin_border_side, bottom=thin_border_side)
    
    ws.append([])
    ws.cell(row=2, column=2, value="Smart Vision Flow Rate Analyzer - Lab Observation Sheet").font = title_font
    
    filename = session.get("metadata", {}).get("filename", f"Run_{video_id[:8]}.mp4")
    ws.cell(row=3, column=2, value=f"Experiment Name: Flow Calibration - {filename}").font = meta_font
    ws.cell(row=4, column=2, value=f"Date/Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}").font = meta_font
    ws.append([])
    ws.append([])
    
    headers = ["BUBBLE", "START", "END", "VOLUME", "TIME"]
    start_row = 7
    start_col = 2
    
    for idx, h in enumerate(headers):
        cell = ws.cell(row=start_row, column=start_col + idx, value=h)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = align_center
        cell.border = thin_border
        
    current_row = start_row + 1
    for idx, t in enumerate(trials):
        row_data = [
            f"Bubble #{t.get('bubble_id', 1)}",
            t["start"],
            t["end"],
            t["volume"],
            t["time"]
        ]
        
        for col_idx, val in enumerate(row_data):
            cell = ws.cell(row=current_row, column=start_col + col_idx, value=val)
            cell.font = cell_font
            cell.border = thin_border
            
            if col_idx == 0:
                cell.alignment = align_center
                cell.number_format = "0"
            elif col_idx in [1, 2, 3, 4]:
                cell.alignment = align_right
                cell.number_format = "0.00"
                
            if idx % 2 == 1:
                cell.fill = zebra_fill
                
        current_row += 1
        
    ws.append([])
    current_row += 1
    
    stats = [
        ("AVERAGE TIME", round(avg_time, 2)),
        ("FLOW RATE (L/min)", round(avg_flow_l_min, 2))
    ]
    
    for label, val in stats:
        cell_lbl = ws.cell(row=current_row, column=start_col, value=label)
        cell_val = ws.cell(row=current_row, column=start_col + 1, value=val)
        
        cell_lbl.font = bold_cell_font
        cell_lbl.alignment = align_left
        cell_lbl.fill = accent_fill
        cell_lbl.border = thin_border
        
        cell_val.font = bold_cell_font
        cell_val.alignment = align_right
        cell_val.fill = accent_fill
        cell_val.border = thin_border
        cell_val.number_format = "0.00"
        
        ws.merge_cells(start_row=current_row, start_column=start_col + 1, end_row=current_row, end_column=start_col + 2)
        for c in range(start_col + 1, start_col + 3):
            ws.cell(row=current_row, column=c).border = thin_border
            ws.cell(row=current_row, column=c).fill = accent_fill
            
        current_row += 1
        
    for col in ws.columns:
        max_len = 0
        for cell in col:
            if cell.row > 4 and cell.value is not None:
                max_len = max(max_len, len(str(cell.value)))
        col_letter = get_column_letter(col[0].column)
        ws.column_dimensions[col_letter].width = max(max_len + 4, 12)
        
    ws.column_dimensions['A'].width = 3
    
    file_stream = io.BytesIO()
    wb.save(file_stream)
    file_stream.seek(0)
    
    filename = f"Lab_Observation_Sheet_{video_id[:8]}.xlsx"
    
    return StreamingResponse(
        file_stream,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename={filename}"}
    )

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=True)
