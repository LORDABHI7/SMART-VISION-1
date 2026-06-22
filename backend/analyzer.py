import cv2
import numpy as np
from sklearn.linear_model import LinearRegression
import os
import subprocess
import shutil

def get_ffmpeg_path(cmd_name="ffmpeg"):
    p = shutil.which(cmd_name)
    if p:
        return p
    for path in [f"/opt/homebrew/bin/{cmd_name}", f"/usr/local/bin/{cmd_name}"]:
        if os.path.exists(path):
            return path
    return cmd_name

def check_codec_support(video_path):
    ext = os.path.splitext(video_path)[1].lower()
    if ext != ".mp4":
        return False, f"unsupported container ({ext})"
        
    ffprobe_path = get_ffmpeg_path("ffprobe")
    try:
        cmd = [
            ffprobe_path, "-v", "error", 
            "-select_streams", "v:0", 
            "-show_entries", "stream=codec_name", 
            "-of", "default=noprint_wrappers=1:nokey=1", 
            video_path
        ]
        result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=5)
        codec = result.stdout.strip().lower()
        if codec in ["h264", "avc"]:
            return True, codec
        return False, codec or "unknown"
    except Exception:
        try:
            cap = cv2.VideoCapture(video_path)
            if not cap.isOpened():
                return False, "unreadable"
            fourcc = int(cap.get(cv2.CAP_PROP_FOURCC))
            cap.release()
            codec = "".join([chr((fourcc >> 8 * i) & 0xFF) for i in range(4)]).strip().lower()
            if any(x in codec for x in ["avc", "h264", "x264"]):
                return True, codec
            return False, codec or "unknown"
        except Exception:
            return False, "unknown"

def transcode_video_to_h264(input_path, output_path):
    ffmpeg_path = get_ffmpeg_path("ffmpeg")
    cmd = [
        ffmpeg_path, "-y", "-i", input_path,
        "-vcodec", "libx264",
        "-pix_fmt", "yuv420p",
        "-preset", "fast",
        "-acodec", "aac",
        output_path
    ]
    try:
        result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=60)
        if result.returncode == 0 and os.path.exists(output_path) and os.path.getsize(output_path) > 0:
            return True
        return False
    except Exception as e:
        print("Transcoding process failed:", e)
        return False

def get_video_metadata(video_path):
    if not os.path.exists(video_path):
        raise FileNotFoundError(f"Video file not found: {video_path}")
        
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        raise ValueError("Could not open video file.")
        
    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    fps = cap.get(cv2.CAP_PROP_FPS)
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    
    if fps <= 0:
        fps = 30.0
        
    duration = total_frames / fps
    cap.release()
    
    return {
        "width": width,
        "height": height,
        "fps": round(fps, 2),
        "total_frames": total_frames,
        "duration": round(duration, 2)
    }

def detect_calibration_markings(video_path):
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        return []
        
    frames_to_average = []
    for _ in range(15):
        ret, frame = cap.read()
        if not ret:
            break
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        frames_to_average.append(gray)
    cap.release()
    
    if not frames_to_average:
        return []
        
    avg_img = np.mean(frames_to_average, axis=0).astype(np.uint8)
    h, w = avg_img.shape
    
    center_col_start = w // 2 - 20
    center_col_end = w // 2 + 20
    roi = avg_img[:, center_col_start:center_col_end]
    
    profile = np.mean(roi, axis=1)
    
    grad = np.abs(np.diff(profile))
    
    peaks = []
    threshold = np.max(grad) * 0.25
    for y in range(1, len(grad) - 1):
        if grad[y] > threshold and grad[y] > grad[y-1] and grad[y] > grad[y+1]:
            peaks.append(y)
            
    filtered_peaks = []
    for p in peaks:
        if not filtered_peaks or (p - filtered_peaks[-1]) > 30:
            filtered_peaks.append(p)
            
    filtered_peaks.sort(reverse=True)
    
    detected_markings = []
    if len(filtered_peaks) >= 2:
        for i, y_val in enumerate(filtered_peaks):
            vol = (i / (len(filtered_peaks) - 1)) * 500.0
            detected_markings.append({"y": y_val, "volume": round(vol, 1)})
    elif len(filtered_peaks) == 1:
        detected_markings.append({"y": filtered_peaks[0], "volume": 0.0})
        
    return detected_markings

def interpolate_volume(y, calibration_points):
    if not calibration_points:
        return 0.0
        
    pts = sorted(calibration_points, key=lambda x: x["volume"])
    
    if len(pts) == 1:
        return float(pts[0]["volume"])
        
    y_vals = [p["y"] for p in pts]
    v_vals = [p["volume"] for p in pts]
    
    if y_vals[0] > y_vals[-1]:
        return float(np.interp(y, y_vals[::-1], v_vals[::-1]))
    else:
        return float(np.interp(y, y_vals, v_vals))

def save_progress(video_path, frame_idx, total_frames):
    try:
        import json
        video_id = os.path.splitext(os.path.basename(video_path))[0]
        base_dir = os.path.dirname(os.path.abspath(video_path))
        progress_dir = os.path.join(base_dir, "..", "processed")
        os.makedirs(progress_dir, exist_ok=True)
        progress_path = os.path.join(progress_dir, f"progress_{video_id}.json")
        with open(progress_path, "w") as f:
            json.dump({"progress": min(100.0, round((frame_idx / total_frames) * 100, 1))}, f)
    except Exception as e:
        print("Failed to save progress:", e)

def track_bubble(video_path, calibration_points, output_processed_path=None):
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        raise ValueError("Could not open video file.")
        
    meta = get_video_metadata(video_path)
    width, height = meta["width"], meta["height"]
    fps = meta["fps"]
    total_frames = meta.get("total_frames", 1)
    
    out_writer = None
    if output_processed_path:
        os.makedirs(os.path.dirname(output_processed_path), exist_ok=True)
        fourcc = cv2.VideoWriter_fourcc(*'mp4v')
        out_writer = cv2.VideoWriter(output_processed_path, fourcc, fps, (width, height))
        
    ret, prev_frame = cap.read()
    if not ret:
        cap.release()
        raise ValueError("Failed to read first frame of video.")
        
    prev_gray = cv2.cvtColor(prev_frame, cv2.COLOR_BGR2GRAY)
    prev_gray = cv2.GaussianBlur(prev_gray, (5, 5), 0)
    
    max_process_frames = 300
    frame_step = max(1, total_frames // max_process_frames)
    
    frame_idx = 1
    roi_x1 = max(0, width // 2 - int(width * 0.20))
    roi_x2 = min(width, width // 2 + int(width * 0.20))
    
    active_tracks = []
    completed_tracks = []
    next_bubble_id = 1
    max_missed_steps = max(3, 15 // frame_step)
    
    valid_frames_count = 0
    rejected_frames_count = 0
    total_bubble_detections = 0
    
    while True:
        ret, frame = cap.read()
        if not ret:
            break
            
        if frame_idx % frame_step != 0:
            frame_idx += 1
            continue
            
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        gray_blurred = cv2.GaussianBlur(gray, (5, 5), 0)
        
        diff = cv2.absdiff(gray_blurred, prev_gray)
        _, thresh = cv2.threshold(diff, 10, 255, cv2.THRESH_BINARY)
        
        mask = np.zeros_like(thresh)
        mask[:, roi_x1:roi_x2] = 255
        thresh_roi = cv2.bitwise_and(thresh, mask)
        
        contours, _ = cv2.findContours(thresh_roi, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        
        detected_ys = []
        for c in contours:
            area = cv2.contourArea(c)
            if area > 15:
                M = cv2.moments(c)
                if M["m00"] > 0:
                    cy = int(M["m01"] / M["m00"])
                    detected_ys.append(cy)
                    
        if not detected_ys:
            try:
                enhanced_diff = cv2.equalizeHist(diff)
                _, thresh_enhanced = cv2.threshold(enhanced_diff, 50, 255, cv2.THRESH_BINARY)
                thresh_roi_enhanced = cv2.bitwise_and(thresh_enhanced, mask)
                contours_enhanced, _ = cv2.findContours(thresh_roi_enhanced, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
                for c in contours_enhanced:
                    area = cv2.contourArea(c)
                    if area > 15:
                        M = cv2.moments(c)
                        if M["m00"] > 0:
                            cy = int(M["m01"] / M["m00"])
                            detected_ys.append(cy)
            except Exception:
                pass
                
        if not detected_ys:
            try:
                thresh_adaptive = cv2.adaptiveThreshold(diff, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 15, -5)
                thresh_roi_adaptive = cv2.bitwise_and(thresh_adaptive, mask)
                contours_adaptive, _ = cv2.findContours(thresh_roi_adaptive, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
                for c in contours_adaptive:
                    area = cv2.contourArea(c)
                    if area > 15:
                        M = cv2.moments(c)
                        if M["m00"] > 0:
                            cy = int(M["m01"] / M["m00"])
                            detected_ys.append(cy)
            except Exception:
                pass
                
        if not detected_ys:
            try:
                edges = cv2.Canny(gray_blurred, 20, 80)
                edges_roi = cv2.bitwise_and(edges, mask)
                contours_edges, _ = cv2.findContours(edges_roi, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
                for c in contours_edges:
                    x_b, y_b, w_b, h_b = cv2.boundingRect(c)
                    if w_b > 10 and w_b > h_b * 1.2:
                        M = cv2.moments(c)
                        if M["m00"] > 0:
                            cy = int(M["m01"] / M["m00"])
                            detected_ys.append(cy)
            except Exception:
                pass
                
        merged_ys = []
        if detected_ys:
            detected_ys.sort()
            current_group = [detected_ys[0]]
            for y in detected_ys[1:]:
                if y - current_group[-1] < 15:
                    current_group.append(y)
                else:
                    merged_ys.append(int(np.mean(current_group)))
                    current_group = [y]
            merged_ys.append(int(np.mean(current_group)))
            
        if merged_ys:
            valid_frames_count += 1
            total_bubble_detections += len(merged_ys)
        else:
            rejected_frames_count += 1
            
        timestamp = frame_idx / fps
        
        active_tracks.sort(key=lambda t: t["y_positions"][-1])
        merged_ys.sort()
        
        matched_detections = set()
        matched_tracks = set()
        
        for track_idx, track in enumerate(active_tracks):
            last_y = track["y_positions"][-1]
            best_det_idx = None
            min_dist = float('inf')
            
            for det_idx, det_y in enumerate(merged_ys):
                if det_idx in matched_detections:
                    continue
                    
                dist = det_y - last_y
                max_upward_travel = -int(height * 0.15) * frame_step
                max_downward_wobble = int(height * 0.03) * frame_step
                if max_upward_travel < dist < max_downward_wobble:
                    abs_dist = abs(dist)
                    if abs_dist < min_dist:
                        min_dist = abs_dist
                        best_det_idx = det_idx
                        
            if best_det_idx is not None:
                det_y = merged_ys[best_det_idx]
                track["y_positions"].append(det_y)
                track["timestamps"].append(timestamp)
                track["frames"].append(frame_idx)
                track["volumes"].append(interpolate_volume(det_y, calibration_points))
                track["missed_frames"] = 0
                matched_detections.add(best_det_idx)
                matched_tracks.add(track_idx)
                
        unmatched_tracks_to_keep = []
        for track_idx, track in enumerate(active_tracks):
            if track_idx not in matched_tracks:
                track["missed_frames"] += 1
                if track["missed_frames"] > max_missed_steps:
                    completed_tracks.append(track)
                else:
                    unmatched_tracks_to_keep.append(track)
            else:
                unmatched_tracks_to_keep.append(track)
        active_tracks = unmatched_tracks_to_keep
        
        for det_idx, det_y in enumerate(merged_ys):
            if det_idx not in matched_detections:
                new_track = {
                    "id": next_bubble_id,
                    "y_positions": [det_y],
                    "timestamps": [timestamp],
                    "frames": [frame_idx],
                    "volumes": [interpolate_volume(det_y, calibration_points)],
                    "missed_frames": 0,
                    "flow_rate_lpm": 0.0,
                    "flow_rate_ml_s": 0.0,
                    "r_squared": 0.0,
                    "status": "Erratic Flow or Tracking Error"
                }
                next_bubble_id += 1
                active_tracks.append(new_track)
                
        if out_writer is not None:
            vis_frame = frame.copy()
            cv2.line(vis_frame, (roi_x1, 0), (roi_x1, height), (0, 255, 255), 1)
            cv2.line(vis_frame, (roi_x2, 0), (roi_x2, height), (0, 255, 255), 1)
            
            for pt in calibration_points:
                cv2.line(vis_frame, (roi_x1, pt["y"]), (roi_x2, pt["y"]), (255, 0, 0), 2)
                cv2.putText(vis_frame, f"{pt['volume']} mL", (roi_x2 + 10, pt["y"] + 5),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 0, 0), 1)
                            
            colors_list = [
                (0, 0, 255),
                (0, 255, 0),
                (255, 100, 0),
                (0, 255, 255),
                (255, 0, 255),
                (255, 150, 0)
            ]
            for track in active_tracks:
                if track["frames"][-1] == frame_idx:
                    det_y = track["y_positions"][-1]
                    vol = track["volumes"][-1]
                    color = colors_list[track["id"] % len(colors_list)]
                    cv2.circle(vis_frame, (width // 2, det_y), 8, color, -1)
                    cv2.putText(vis_frame, f"B#{track['id']}: {vol:.1f} mL", (width // 2 - 50, det_y - 15),
                                cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 1, cv2.LINE_AA)
            out_writer.write(vis_frame)
            
        prev_gray = gray_blurred
        if total_frames > 0 and frame_idx % 15 == 0:
            save_progress(video_path, frame_idx, total_frames)
        frame_idx += 1
        
    cap.release()
    if out_writer is not None:
        out_writer.release()
        temp_processed_path = output_processed_path + ".temp.mp4"
        try:
            if os.path.exists(output_processed_path):
                shutil.move(output_processed_path, temp_processed_path)
                success = transcode_video_to_h264(temp_processed_path, output_processed_path)
                if not success:
                    shutil.move(temp_processed_path, output_processed_path)
                else:
                    if os.path.exists(temp_processed_path):
                        os.remove(temp_processed_path)
        except Exception as e:
            print("Failed to transcode processed video to H.264:", e)
            if os.path.exists(temp_processed_path) and not os.path.exists(output_processed_path):
                shutil.move(temp_processed_path, output_processed_path)
        
    completed_tracks.extend(active_tracks)
    
    cal_volumes = [p["volume"] for p in calibration_points]
    total_vol_span = max(cal_volumes) - min(cal_volumes) if len(cal_volumes) >= 2 else 10.0
    min_vol_span = max(0.1, min(1.0, total_vol_span * 0.05))
    
    valid_bubbles = []
    min_track_len = max(2, 5 // frame_step)
    for track in completed_tracks:
        if len(track["frames"]) >= min_track_len:
            vol_span = abs(track["volumes"][-1] - track["volumes"][0])
            if vol_span >= min_vol_span:
                valid_bubbles.append(track)
                
    for track in valid_bubbles:
        times = np.array(track["timestamps"]).reshape(-1, 1)
        volumes = np.array(track["volumes"])
        
        model = LinearRegression()
        model.fit(times, volumes)
        
        slope_ml_s = model.coef_[0]
        intercept = model.intercept_
        r_squared = model.score(times, volumes)
        
        track["flow_rate_ml_s"] = float(slope_ml_s)
        track["flow_rate_lpm"] = float(slope_ml_s * 0.06)
        track["r_squared"] = float(r_squared)
        track["status"] = "Highly Accurate Measurement" if r_squared > 0.95 else "Erratic Flow or Tracking Error"
        track["predicted_volumes"] = [float(slope_ml_s * t + intercept) for t in track["timestamps"]]
        
    if not valid_bubbles:
        if total_bubble_detections == 0:
            status = "Bubble Not Detected"
            message = "Bubble Not Detected: No bubble contours could be identified in the tube region."
        else:
            status = "Bubble Tracking Lost"
            message = "Bubble Tracking Lost: Bubbles were detected but lost before tracking could complete."
            
        diagnostics = {
            "video_loaded": "Yes",
            "total_frames": total_frames,
            "frames_processed": frame_idx - 1,
            "valid_frames": valid_frames_count,
            "rejected_frames": rejected_frames_count,
            "bubble_detections": total_bubble_detections,
            "tracking_confidence": 0.0,
            "calibration_status": f"Valid ({len(calibration_points)} markers)",
            "flow_rate_status": status
        }
        
        return {
            "metadata": meta,
            "measurements": [
                {
                    "frame": f_idx,
                    "timestamp": round(f_idx / fps, 3),
                    "bubble_id": None,
                    "y_position": None,
                    "volume": None,
                    "predicted_volume": None,
                    "detected": False
                }
                for f_idx in range(1, frame_idx)
            ],
            "results": {
                "flow_rate_lpm": 0.0,
                "flow_rate_ml_s": 0.0,
                "r_squared": 0.0,
                "status": status,
                "message": message,
                "bubbles": [],
                "diagnostics": diagnostics
            }
        }
        
    measurements = []
    for f_idx in range(1, frame_idx):
        timestamp = f_idx / fps
        detected_in_frame = []
        for track in valid_bubbles:
            if f_idx in track["frames"]:
                idx = track["frames"].index(f_idx)
                detected_in_frame.append({
                    "frame": f_idx,
                    "timestamp": round(timestamp, 3),
                    "bubble_id": track["id"],
                    "y_position": track["y_positions"][idx],
                    "volume": round(track["volumes"][idx], 2),
                    "predicted_volume": round(track["predicted_volumes"][idx], 2),
                    "detected": True
                })
        if detected_in_frame:
            measurements.extend(detected_in_frame)
        else:
            measurements.append({
                "frame": f_idx,
                "timestamp": round(timestamp, 3),
                "bubble_id": None,
                "y_position": None,
                "volume": None,
                "predicted_volume": None,
                "detected": False
            })
            
    avg_flow_rate_ml_s = np.mean([abs(b["flow_rate_ml_s"]) for b in valid_bubbles])
    avg_flow_rate_lpm = np.mean([abs(b["flow_rate_lpm"]) for b in valid_bubbles])
    avg_r_squared = np.mean([b["r_squared"] for b in valid_bubbles])
    overall_status = "Highly Accurate Measurement" if avg_r_squared > 0.95 else "Erratic Flow or Tracking Error"
    
    bubble_summaries = [
        {
            "id": b["id"],
            "flow_rate_ml_s": round(abs(b["flow_rate_ml_s"]), 2),
            "flow_rate_lpm": round(abs(b["flow_rate_lpm"]), 4),
            "r_squared": round(b["r_squared"], 4),
            "status": b["status"],
            "start_time": round(b["timestamps"][0], 2),
            "end_time": round(b["timestamps"][-1], 2)
        }
        for b in sorted(valid_bubbles, key=lambda x: x["id"])
    ]
    
    diagnostics = {
        "video_loaded": "Yes",
        "total_frames": total_frames,
        "frames_processed": frame_idx - 1,
        "valid_frames": valid_frames_count,
        "rejected_frames": rejected_frames_count,
        "bubble_detections": total_bubble_detections,
        "tracking_confidence": round(avg_r_squared, 4),
        "calibration_status": f"Valid ({len(calibration_points)} markers)",
        "flow_rate_status": overall_status
    }
    
    return {
        "metadata": meta,
        "measurements": measurements,
        "results": {
            "flow_rate_lpm": round(avg_flow_rate_lpm, 4),
            "flow_rate_ml_s": round(avg_flow_rate_ml_s, 2),
            "r_squared": round(avg_r_squared, 4),
            "status": overall_status,
            "message": f"Regression fit successful across {len(valid_bubbles)} bubbles.",
            "bubbles": bubble_summaries,
            "diagnostics": diagnostics
        }
    }
