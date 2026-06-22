from analyzer import detect_calibration_markings, track_bubble, get_video_metadata
import os

def run_test():
    video_path = "data/sample_bubble_meter.mp4"
    if not os.path.exists(video_path):
        print(f"Error: {video_path} does not exist.")
        return
        
    print("1. Testing Video Metadata...")
    meta = get_video_metadata(video_path)
    print(f"Metadata: {meta}")
    
    print("\n2. Testing Auto-Calibration Line Detection...")
    detected_markings = detect_calibration_markings(video_path)
    print(f"Detected {len(detected_markings)} calibration lines:")
    for mark in detected_markings:
        print(f"  Pixel Y: {mark['y']} -> Volume Guess: {mark['volume']} mL")
        
    if not detected_markings:
        print("Error: No markings detected.")
        return
        
    print("\n3. Testing Bubble Tracking and Flow Rate Regression...")
    output_video_path = "data/processed_sample_bubble_meter.mp4"
    
    analysis = track_bubble(video_path, detected_markings, output_processed_path=output_video_path)
    
    results = analysis["results"]
    print("Analysis results:")
    print(f"  Flow Rate (LPM): {results['flow_rate_lpm']} LPM")
    print(f"  Flow Rate (mL/s): {results['flow_rate_ml_s']} mL/s")
    print(f"  R-squared: {results['r_squared']}")
    print(f"  Status: {results['status']}")
    print(f"  Message: {results['message']}")
    print(f"  Total measurements recorded: {len(analysis['measurements'])}")
    print(f"  Processed video saved at: {output_video_path}")
    
    print("\nIndividual Bubbles Detected:")
    for b in results.get("bubbles", []):
        print(f"  Bubble #{b['id']}: Start={b['start_time']}s, End={b['end_time']}s, Flow Rate={b['flow_rate_lpm']:.4f} LPM, R²={b['r_squared']:.4f}")

if __name__ == "__main__":
    run_test()
