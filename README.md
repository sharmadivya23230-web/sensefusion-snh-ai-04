# SenseFusion — Missing-Sensor Intelligence (`SNH-AI-04`)

**Track:** AI (`SNH-AI-04`) | **Registration ID:** `SNH-7K2MQ`  
**Author:** Divya Rajendraprasad Sharma

## What It Does
SenseFusion fuses multi-sensor telemetry (`camera`, `audio`, `vibration`) under unreliable edge conditions:
- Normalizes heterogeneous sensor scales into a unified `0-100` risk space.
- Tracks rolling EWMA baselines and flags statistical outliers (`z >= 2.5`).
- Reconstructs missing or noisy sensor signals using cross-modal correlation factors.
- Computes prediction **confidence** vs. **uncertainty** and **sensor divergence**.
- Automatically switches between **Full Nominal Fusion**, **Degraded Inference Mode**, and **Safe Fallback Mode**, while recording a timestamped audit log with JSON export.

## Run Locally
```bash
pip install -r requirements.txt
python app.py