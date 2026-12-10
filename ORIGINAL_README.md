# Hand Gesture Volume Control System

A real-time computer vision project that allows users to control system volume using hand gestures via webcam.

---

## Features
- Real-time hand tracking using **MediaPipe**
- Thumb and index finger distance-based volume control
- System audio control using **PyCaw**
- Smooth OpenCV video processing
- Low-latency gesture interaction

---

## Tech Stack
- Python
- OpenCV
- MediaPipe
- NumPy
- PyCaw
- Comtypes

---

## How It Works
- Webcam captures hand movements
- MediaPipe detects hand landmarks
- Distance between thumb & index finger is calculated
- Volume is mapped based on distance
- System volume is updated in real time

## How to Run
```bash
pip install -r requirements.txt
python main.py