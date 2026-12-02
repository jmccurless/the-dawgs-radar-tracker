import math
import time
import threading
import serial
import torch
import pygame
from ncps.torch import CfC
from collections import deque

# --- 1. Load 3-Class Liquid AI Model ---
liquid_model = CfC(input_size=3, units=32, proj_size=3)
liquid_model.load_state_dict(torch.load("my_trained_radar_model.pt"))
liquid_model.eval()

class_names = {0: "Empty Room", 1: "Standing Still", 2: "Human Walking"}

# Track up to 3 persistent people by position instead of raw radar slot
TRACK_TIMEOUT = 2.0        # Seconds to hold a target if the radar drops them while still
MAX_MATCH_DIST = 3.0       # Max feet a person can move between frames (0.1s) to keep same ID

tracked_people = [
    {
        "x": 0.0, "y": 0.0, "speed": 0.0,
        "active": False, "last_seen": 0.0,
        "status": "No Target",
        "window": deque(maxlen=20)
    }
    for _ in range(3)
]

targets = tracked_people
running = True

def decode_hlk(byte_data):
    val = byte_data[0] + (byte_data[1] << 8)
    if val == 0:
        return 0
    if val & 0x8000:
        return val & 0x7FFF
    else:
        return -val

# --- 2. Background Radar & AI Thread ---
def radar_loop():
    global running
    ser = serial.Serial('/dev/ttyAMA0', 256000, timeout=1)
    try:
        while running:
            if ser.read(1) == b'\xaa':
                if ser.read(1) == b'\xff' and ser.read(1) == b'\x03' and ser.read(1) == b'\x00':
                    payload = ser.read(26)
                    if len(payload) == 26:
                        now = time.time()

                        # 1. Read all valid raw detections in this frame
                        raw_detections = []
                        for i in range(3):
                            offset = i * 8
                            x_ft = decode_hlk(payload[offset : offset + 2]) / 304.8
                            y_ft = decode_hlk(payload[offset + 2 : offset + 4]) / 304.8
                            speed_fps = decode_hlk(payload[offset + 4 : offset + 6]) / 30.48
                            if y_ft > 0.1 or abs(x_ft) > 0.1:
                                raw_detections.append((x_ft, y_ft, speed_fps))

                        # 2. Match raw detections to closest existing tracked person
                        matched_tracks = set()
                        unmatched_dets = []

                        for det in raw_detections:
                            dx, dy, dspd = det
                            best_idx = -1
                            best_dist = MAX_MATCH_DIST

                            for idx, p in enumerate(tracked_people):
                                if p["active"] and idx not in matched_tracks:
                                    dist = math.hypot(dx - p["x"], dy - p["y"])
                                    if dist < best_dist:
                                        best_dist = dist
                                        best_idx = idx

                            if best_idx != -1:
                                p = tracked_people[best_idx]
                                p["x"], p["y"], p["speed"] = dx, dy, dspd
                                p["last_seen"] = now
                                matched_tracks.add(best_idx)
                            else:
                                unmatched_dets.append(det)

                        # 3. Assign any new detections to free slots
                        for det in unmatched_dets:
                            dx, dy, dspd = det
                            for idx, p in enumerate(tracked_people):
                                if not p["active"] and idx not in matched_tracks:
                                    p["x"], p["y"], p["speed"] = dx, dy, dspd
                                    p["active"] = True
                                    p["last_seen"] = now
                                    p["window"].clear()
                                    matched_tracks.add(idx)
                                    break

                        # 4. Update AI windows & expire timed-out targets
                        for idx, p in enumerate(tracked_people):
                            if not p["active"]:
                                continue

                            # If radar dropped them briefly, hold last position with 0 speed
                            if idx not in matched_tracks:
                                if now - p["last_seen"] > TRACK_TIMEOUT:
                                    p["active"] = False
                                    p["status"] = "No Target"
                                    p["window"].clear()
                                    continue
                                else:
                                    p["speed"] = 0.0

                            p["window"].append([p["x"], p["y"], p["speed"]])

                            if len(p["window"]) == 20:
                                input_tensor = torch.tensor([list(p["window"])], dtype=torch.float32)
                                with torch.no_grad():
                                    preds, _ = liquid_model(input_tensor)
                                    probs = torch.softmax(preds[:, -1, :], dim=-1)[0]
                                    conf, pred_idx = torch.max(probs, dim=0)
                                    label = class_names.get(pred_idx.item(), "Unknown")
                                    p["status"] = f"{label} ({conf.item()*100:.0f}%)"
                            else:
                                p["status"] = "Gathering..."
    finally:
        ser.close()

threading.Thread(target=radar_loop, daemon=True).start()

# --- 3. MW2 Heartbeat Sensor UI (Pygame) ---
pygame.init()
WIDTH, HEIGHT = 900, 600
screen = pygame.display.set_mode((WIDTH, HEIGHT))
pygame.display.set_caption("HLK-LD2450 Multi-Target Heartbeat Sensor")
clock = pygame.time.Clock()

font_hud = pygame.font.SysFont("monospace", 18, bold=True)
font_small = pygame.font.SysFont("monospace", 14)

BG_COLOR = (6, 20, 32)
GRID_COLOR = (25, 110, 145)
SWEEP_COLOR = (60, 210, 255)
BLIP_CORE = (255, 255, 255)
BLIP_COLORS = [(255, 65, 65), (255, 180, 50), (190, 90, 255)]  # Red, Amber, Purple
TEXT_COLOR = (140, 235, 255)

ORIGIN = (WIDTH // 2, HEIGHT - 50)
MAX_RANGE_FT = 20.0
PIXELS_PER_FT = (HEIGHT - 120) / MAX_RANGE_FT

sweep_radius = 0
fullscreen = False

while running:
    for event in pygame.event.get():
        if event.type == pygame.QUIT:
            running = False
        elif event.type == pygame.KEYDOWN:
            if event.key == pygame.K_ESCAPE:
                running = False
            elif event.key == pygame.K_f:
                fullscreen = not fullscreen
                flags = pygame.FULLSCREEN if fullscreen else 0
                screen = pygame.display.set_mode((WIDTH, HEIGHT), flags)

    screen.fill(BG_COLOR)

    # Semicircular range rings (5, 10, 15, 20 ft)
    for dist in [5, 10, 15, 20]:
        r = int(dist * PIXELS_PER_FT)
        rect = pygame.Rect(ORIGIN[0] - r, ORIGIN[1] - r, r * 2, r * 2)
        pygame.draw.arc(screen, GRID_COLOR, rect, 0, math.pi, 2)
        lbl = font_small.render(f"{dist} ft", True, GRID_COLOR)
        screen.blit(lbl, (ORIGIN[0] + 6, ORIGIN[1] - r - 18))

    # 60-degree FOV boundary lines
    max_r = int(MAX_RANGE_FT * PIXELS_PER_FT)
    for angle_deg in [30, 90, 150]:
        rad = math.radians(angle_deg)
        end_x = ORIGIN[0] + int(max_r * math.cos(rad))
        end_y = ORIGIN[1] - int(max_r * math.sin(rad))
        pygame.draw.line(screen, GRID_COLOR, ORIGIN, (end_x, end_y), 1)

    # Expanding sonar sweep wave
    sweep_radius = (sweep_radius + 4) % max_r
    sweep_rect = pygame.Rect(ORIGIN[0] - sweep_radius, ORIGIN[1] - sweep_radius,
                             sweep_radius * 2, sweep_radius * 2)
    pygame.draw.arc(screen, SWEEP_COLOR, sweep_rect, 0, math.pi, 3)
    pygame.draw.circle(screen, SWEEP_COLOR, ORIGIN, 6)

    # Plot all active targets + HUD list
    active_count = 0
    for i, t in enumerate(targets):
        color = BLIP_COLORS[i]
        if t["active"]:
            active_count += 1
            bx = ORIGIN[0] + int(t["x"] * PIXELS_PER_FT)
            by = ORIGIN[1] - int(t["y"] * PIXELS_PER_FT)
            pygame.draw.circle(screen, color, (bx, by), 16, 2)
            pygame.draw.circle(screen, color, (bx, by), 10)
            pygame.draw.circle(screen, BLIP_CORE, (bx, by), 4)

            tag = font_small.render(f"T{i+1}", True, BLIP_CORE)
            screen.blit(tag, (bx + 14, by - 10))

            hud_line = font_hud.render(
                f"T{i+1}: {t['status']}  ({t['y']:.1f} ft, {t['speed']:.1f} ft/s)",
                True, color
            )
        else:
            hud_line = font_hud.render(f"T{i+1}: ---", True, GRID_COLOR)

        screen.blit(hud_line, (20, 15 + i * 26))

    footer = font_small.render(
        f"TARGETS DETECTED: {active_count}/3   [F: Fullscreen | ESC: Quit]",
        True, TEXT_COLOR
    )
    screen.blit(footer, (20, HEIGHT - 28))

    pygame.display.flip()
    clock.tick(60)

pygame.quit()
