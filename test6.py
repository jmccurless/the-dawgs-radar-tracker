import serial
import torch
from ncps.torch import CfC
from collections import deque

# 1. Initialize the Liquid AI Model
# input_size=3 (X, Y, Speed), units=32 (Liquid neurons), proj_size=4 (Empty, Crawling, Walking, Falling)
liquid_model = CfC(input_size=3, units=32, proj_size=3)

# Load your trained weights
liquid_model.load_state_dict(torch.load("my_trained_radar_model.pt"))
liquid_model.eval() # Set PyTorch to evaluation/live mode

# 2. Create a rolling window to store the last 20 frames (2 seconds of time)
rolling_window = deque(maxlen=20)

# Open UART0 on GPIO 14/15
ser = serial.Serial('/dev/ttyAMA0', 256000, timeout=1)
print("Listening for radar data (AI Inference running at 10 frames per second)...")

def decode_hlk(byte_data):
    val = byte_data[0] + (byte_data[1] << 8)
    if val == 0:
        return 0
    if val & 0x8000:
        return val & 0x7FFF
    else:
        return -val

# Map the AI's numerical output (0, 1, 2, 3) back to human-readable labels
class_names = {0: "Empty Room", 1: "Standing Still", 2: "Human Walking"}

try:
    while True:
        # Sync to header
        if ser.read(1) == b'\xaa':
            if ser.read(1) == b'\xff' and ser.read(1) == b'\x03' and ser.read(1) == b'\x00':
                payload = ser.read(26)
                
                if len(payload) == 26:
                    # Process EVERY frame (No timers)
                    t1_x_ft = decode_hlk(payload[0:2]) / 304.8
                    t1_y_ft = decode_hlk(payload[2:4]) / 304.8
                    t1_speed_fps = decode_hlk(payload[4:6]) / 30.48
                    
                    # Add current physical data to our 2-second memory bank
                    rolling_window.append([t1_x_ft, t1_y_ft, t1_speed_fps])
                    
                    ai_status = "Gathering baseline data..."
                    
                    # 3. Only run AI if the memory bank is full (20 frames)
                    if len(rolling_window) == 20:
                        # Convert our memory bank into a PyTorch tensor
                        # Shape becomes: [Batch=1, TimeSteps=20, Features=3]
                        input_tensor = torch.tensor([list(rolling_window)], dtype=torch.float32)
                        
                        # Feed the 2 seconds of movement to the Liquid Neural Network
                        with torch.no_grad():
                            predictions, _ = liquid_model(input_tensor)
                            
                            # Grab the AI's final conclusion at the end of the 2-second window
                            final_prediction = predictions[:, -1, :]
                            
                            # Find which of the 4 categories has the highest probability
                            predicted_class = torch.argmax(final_prediction, dim=-1).item()
                            ai_status = f"AI: {class_names.get(predicted_class, 'Unknown')}"

                    # 4. Print the live stats and the AI's decision
                    if t1_y_ft == 0 and t1_x_ft == 0:
                        print(f"No target | {ai_status}")
                    else:
                        if abs(t1_x_ft) < 0.10:
                            pos_str = "Center"
                        elif t1_x_ft < 0:
                            pos_str = f"{abs(t1_x_ft):.2f} ft Left"
                        else:
                            pos_str = f"{t1_x_ft:.2f} ft Right"
                            
                        print(f"Dist: {t1_y_ft:.2f} ft | Pos: {pos_str} | Speed: {t1_speed_fps:.2f} ft/s || {ai_status}")
                    
except KeyboardInterrupt:
    ser.close()
