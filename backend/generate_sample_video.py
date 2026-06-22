import cv2
import numpy as np
import os

def generate_video(output_path="sample_bubble_meter.mp4", duration=10, fps=30):
    width, height = 480, 640
    fourcc = cv2.VideoWriter_fourcc(*'mp4v')
    out = cv2.VideoWriter(output_path, fourcc, fps, (width, height))
    
    graduations = [
        {"y": 550, "volume": 0, "label": "0 mL"},
        {"y": 450, "volume": 100, "label": "100 mL"},
        {"y": 350, "volume": 200, "label": "200 mL"},
        {"y": 250, "volume": 300, "label": "300 mL"},
        {"y": 150, "volume": 400, "label": "400 mL"},
        {"y": 50, "volume": 500, "label": "500 mL"}
    ]
    
    bubble_start_y = 580
    bubble_speed = 50.0
    bubble_radius = 18
    
    for frame_idx in range(duration * fps):
        t = frame_idx / fps
        frame = np.ones((height, width, 3), dtype=np.uint8) * 240
        
        tube_left = width // 2 - 40
        tube_right = width // 2 + 40
        cv2.line(frame, (tube_left, 0), (tube_left, height), (100, 100, 100), 2)
        cv2.line(frame, (tube_right, 0), (tube_right, height), (100, 100, 100), 2)
        
        for grad in graduations:
            y = grad["y"]
            label = grad["label"]
            cv2.line(frame, (tube_left, y), (tube_right, y), (50, 50, 50), 2)
            cv2.putText(frame, label, (tube_right + 10, y + 5), 
                        cv2.FONT_HERSHEY_SIMPLEX, 0.5, (50, 50, 50), 1, cv2.LINE_AA)
            
        bubble_spawns = [0.0, 2.5, 5.0, 7.5]
        for spawn_t in bubble_spawns:
            if t >= spawn_t:
                age = t - spawn_t
                y_pos = int(bubble_start_y - (bubble_speed * age) - 5 * np.sin(2 * np.pi * 0.1 * age))
                
                if y_pos > 30 and y_pos < height:
                    center_x = width // 2
                    
                    cv2.ellipse(frame, (center_x, y_pos), (36, 12), 0, 0, 180, (40, 40, 40), 2)
                    cv2.ellipse(frame, (center_x, y_pos + 6), (36, 10), 0, 0, 180, (60, 60, 60), 2)
                    
                    cv2.circle(frame, (tube_left + 4, y_pos), 3, (30, 30, 30), -1)
                    cv2.circle(frame, (tube_right - 4, y_pos), 3, (30, 30, 30), -1)
                    
                    cv2.ellipse(frame, (center_x - 10, y_pos + 3), (8, 3), 0, 0, 180, (255, 255, 255), 1)

        noise = np.random.normal(0, 2, (height, width, 3)).astype(np.int16)
        frame = np.clip(frame.astype(np.int16) + noise, 0, 255).astype(np.uint8)
        
        out.write(frame)
        
    out.release()
    print(f"Sample video generated at: {output_path}")

if __name__ == "__main__":
    os.makedirs("data", exist_ok=True)
    generate_video("data/sample_bubble_meter.mp4")
