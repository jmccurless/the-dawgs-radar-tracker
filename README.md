# The Dawgs – mmWave Radar Tracker

**Course:** IT 254 – Hardware and Software Concepts 
**Group:** Group 3 – The Dawgs  
**Author:** Jack Curless (Individual Project Repository & Documentation)  
**Team Members:** Jack Curless, Owen McGrath, Aaron Bestler, Uriah Blair, Jon Hubal  

---
## 1. Project Overview
This project is an offline, real-time motion tracking and classification setup running on a **Raspberry Pi 5** with a **24GHz mmWave Radar Sensor (HLK-LD2450)**. The Pi reads target trajectory data over serial UART and feeds it into a lightweight local neural network to classify what is happening in the room.

- **Original Goal:** Tell the difference between people walking, running, falling, and crawling based on movement and height.
- **Final Scope:** After testing, we found out the HLK-LD2450 doesn't actually pick up vertical height changes, so we simplified the model to focus on **empty room**, **standing still**, and **walking**.
- **Possible Use Cases:** Fire and rescue, law enforcement, and general security monitoring.

---

## 2. Hardware Architecture & Bill of Materials
* **Compute Node:** Raspberry Pi 5

* **Radar Sensor:** [Hi-Link HLK-LD2450 24GHz mmWave Human Presence & Trajectory Sensor](https://www.hlktech.net/index.php?id=988)
* **Other Parts:** Jumper cables / Arduino cabling and an external display
* **Sensor Mount:** Custom 3D-printed stand designed by Uriah to keep the radar upright ([Tinkercad 3D Model](https://www.tinkercad.com/things/hxSJa5kXIYv-the-dawgs-stand/edit?returnTo=https%3A%2F%2Fwww.tinkercad.com%2Fdashboard))
  - **Stand Size:** 45.0 mm tall × 20.0 mm wide
  - **Slot Tolerance:** At least 2.0 mm thick so the sensor slides in properly

### HLK-LD2450 to Raspberry Pi 5 Wiring
The radar talks to the Pi 5 over UART (default 115200 baud):

| HLK-LD2450 Pin | Function | Raspberry Pi 5 GPIO Pin | Physical Pin Number |
| :--- | :--- | :--- | :--- |
| **5V** | Power Supply (5V) | 5V Power | **Pin 2 or 4** |
| **GND** | Ground | Ground (GND) | **Pin 6, 9, 14, or 20** |
| **TX** | Radar Transmitter | **GPIO 15 (RXD)** | **Pin 10** |
| **RX** | Radar Receiver | **GPIO 14 (TXD)** | **Pin 8** |

---

## 3. System Setup & Environment Configuration

### I2C & Serial Interface Verification
```bash
sudo apt update
sudo apt install i2c-tools
i2cdetect -y 1
```

  ### AI Runtime, Model Deployment & Troubleshooting

**Pre-First Meeting Preparations**
* Brainstormed project ideas and locked in the hardware list.
* I ordered the HLK-LD2450 24GHz mmWave sensor off Amazon.
* Uriah looked up the GPIO pinouts and cabling needed to wire the sensor to the Pi.

**First Group Meeting (10/24)**
* Checked physical connectivity between the HLK-LD2450 and the Raspberry Pi.
* Used Gemini to write a quick Python test script just to confirm the Pi was actually receiving data.
* Built a parsing script to turn the raw hex output from the sensor into readable numbers.
* Went through four different versions of the parser before getting the output clean and easy to read.

**Second Group Meeting (11/3)**
* Wired the sensor fully to the Raspberry Pi 5.
* Tested local AI runtimes: tried Ollama first, realized it was too heavy and not what we needed, uninstalled it, and installed Homebrew + llama.cpp instead.
* Decided to use a PyTorch-based Closed-Form Continuous-Time (CfC) neural network rather than a full Liquid Foundation Model (LFM) to keep RAM usage and latency low on the Pi 5.
* Ran our first AI inference test and adjusted the output so the tracked object's position was actually readable for a demo (Jon and Owen had to leave around this point).
* Put together a data collection script to gather training samples. The first run logged 0 data—turned out our sensor wiring to the Pi had gotten messed up.
* Fixed the cabling and worked with Aaron to record our first baseline runs (empty room and walking) so the CfC model had something to train on.

**Third Group Meeting (11/19) (I wasn't present due to Thanksgiving break)**

- The group hooked the sensor back up and tried training the model on crawling and falling alongside the earlier walking and empty room data.
- Initial testing went pretty poorly—the model's predictions were way off.
- Even with more training data, accuracy was still iffy. After digging into the sensor specs, they realized the HLK-LD2450 can't detect vertical height changes, which explained why crawling and falling weren't working.
- Then they decided to change the field they had in `data_logger.py` and `test6.py` to standing instead of crawling and removed falling.
- They finished up by using Gemini to build a visual display script (`heartbeat_radar.py`) and tested it to make sure the live output looked good.

### Known Limitations
- **3-Target Maximum:** The system can track up to 3 people at the same time. That's a hard limit of the HLK-LD2450 sensor, so anyone beyond that won't show up.
- **Stationary Timeout:** If someone stands completely still for too long, the radar stops picking them up and they'll disappear from the display until they move again.
- **No Height Detection:** Because the sensor only tracks 2D position and movement, it can't tell vertical height changes (which is why we dropped crawling and falling).

## Documentation Notes
- This README was created with the assistance of Gemini
