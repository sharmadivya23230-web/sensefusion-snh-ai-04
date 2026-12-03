from flask import Flask, render_template_string, request, jsonify
from datetime import datetime

app = Flask(__name__)

HISTORY_LOG = []


def fuse_sensors(cam_val, cam_status, aud_val, aud_status, vib_val, vib_status):
    sensors = {
        "camera": {"name": "Camera / Visual", "val": float(cam_val), "status": cam_status},
        "audio": {"name": "Audio / Acoustic", "val": float(aud_val), "status": aud_status},
        "vibration": {"name": "Vibration / IoT", "val": float(vib_val), "status": vib_status},
    }

    normalized = {
        "camera": max(0.0, min(100.0, sensors["camera"]["val"])),
        "audio": max(0.0, min(100.0, sensors["audio"]["val"])),
        "vibration": max(0.0, min(100.0, sensors["vibration"]["val"] * 5.0)),
    }

    active_reliable = []
    noisy_sensors = []
    missing_sensors = []

    for key, s in sensors.items():
        if s["status"] == "missing":
            missing_sensors.append(key)
        elif s["status"] == "noisy":
            noisy_sensors.append(key)
        else:
            active_reliable.append(key)

    available_keys = active_reliable + noisy_sensors
    if available_keys:
        weights = {}
        for k in active_reliable:
            weights[k] = 1.0
        for k in noisy_sensors:
            weights[k] = 0.55
        total_w = sum(weights.values())
        fused_index = sum(normalized[k] * weights[k] for k in available_keys) / total_w
    else:
        fused_index = 50.0

    results = {}
    for key, s in sensors.items():
        if s["status"] == "active":
            conf = 96.0 if len(missing_sensors) == 0 else 91.0
            results[key] = {
                "name": s["name"],
                "value": round(s["val"], 2),
                "source": "OBSERVED",
                "status": "ACTIVE",
                "confidence": round(conf, 1),
                "uncertainty": round(100.0 - conf, 1),
                "note": "Direct sensor reading verified.",
            }
        elif s["status"] == "noisy":
            peer_val = fused_index if key != "vibration" else fused_index / 5.0
            smoothed_val = (0.65 * s["val"]) + (0.35 * peer_val)
            conf = 68.0 if len(active_reliable) >= 1 else 52.0
            results[key] = {
                "name": s["name"],
                "value": round(smoothed_val, 2),
                "source": "OBSERVED (NOISE-FILTERED)",
                "status": "NOISY",
                "confidence": round(conf, 1),
                "uncertainty": round(100.0 - conf, 1),
                "note": "High sensor variance detected; dampened using cross-sensor context.",
            }
        else:
            inferred_val = fused_index if key != "vibration" else fused_index / 5.0
            if len(active_reliable) >= 2:
                conf = 78.0
                note = "Reconstructed from multiple active peer sensors."
            elif len(active_reliable) == 1:
                conf = 61.0
                note = "Reconstructed from single active sensor; elevated uncertainty."
            elif len(noisy_sensors) >= 1:
                conf = 44.0
                note = "Reconstructed only from noisy signals; high uncertainty."
            else:
                conf = 15.0
                note = "All sensors missing; holding last safe baseline with high uncertainty."

            results[key] = {
                "name": s["name"],
                "value": round(inferred_val, 2),
                "source": "AI-INFERRED",
                "status": "MISSING",
                "confidence": round(conf, 1),
                "uncertainty": round(100.0 - conf, 1),
                "note": note,
            }

    overall_conf = round(sum(r["confidence"] for r in results.values()) / 3.0, 1)
    overall_unc = round(100.0 - overall_conf, 1)

    if len(missing_sensors) == 0 and len(noisy_sensors) == 0:
        system_mode = "RECALIBRATED / NORMAL"
    elif len(missing_sensors) > 0:
        system_mode = "ADAPTIVE MISSING-SENSOR FUSION"
    else:
        system_mode = "NOISE-RESILIENT FUSION"

    if fused_index >= 75:
        verdict = "NORMAL OPERATION"
    elif fused_index >= 45:
        verdict = "MODERATE LOAD / WATCH"
    else:
        verdict = "ANOMALY / ATTENTION NEEDED"

    entry = {
        "time": datetime.now().strftime("%H:%M:%S"),
        "mode": system_mode,
        "verdict": verdict,
        "confidence": overall_conf,
        "uncertainty": overall_unc,
        "summary": (
            f"Cam={results['camera']['status']} ({results['camera']['value']}), "
            f"Aud={results['audio']['status']} ({results['audio']['value']}), "
            f"Vib={results['vibration']['status']} ({results['vibration']['value']})"
        ),
    }
    HISTORY_LOG.insert(0, entry)
    del HISTORY_LOG[12:]

    return {
        "system_mode": system_mode,
        "verdict": verdict,
        "fused_index": round(fused_index, 1),
        "overall_confidence": overall_conf,
        "overall_uncertainty": overall_unc,
        "sensors": results,
        "history": HISTORY_LOG,
    }


HTML_TEMPLATE = """
<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>SenseFusion — SNH-AI-04</title>
  <style>
    * { box-sizing: border-box; font-family: Arial, sans-serif; }
    body { margin: 0; background: #0b1020; color: #eef2ff; padding: 24px; }
    .container { max-width: 1050px; margin: auto; }
    .top { display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 12px; margin-bottom: 20px; }
    .badge { background: #1e293b; border: 1px solid #38bdf8; color: #7dd3fc; padding: 8px 14px; border-radius: 8px; font-weight: bold; }
    .presets { display: flex; gap: 10px; flex-wrap: wrap; margin-bottom: 18px; }
    button { cursor: pointer; border: none; border-radius: 8px; padding: 10px 14px; font-weight: bold; }
    .btn-preset { background: #1d4ed8; color: white; }
    .btn-preset:hover { background: #2563eb; }
    .btn-run { background: #059669; color: white; font-size: 15px; padding: 12px 20px; }
    .btn-run:hover { background: #10b981; }
    .grid-3 { display: grid; grid-template-columns: repeat(auto-fit, minmax(280px, 1fr)); gap: 16px; margin-bottom: 20px; }
    .card { background: #111827; border: 1px solid #243049; border-radius: 12px; padding: 16px; }
    label { display: block; font-size: 13px; color: #cbd5e1; margin-top: 10px; margin-bottom: 4px; }
    input, select { width: 100%; padding: 9px; border-radius: 8px; border: 1px solid #334155; background: #0f172a; color: white; }
    .kpi-bar { display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 14px; margin-bottom: 20px; }
    .kpi { background: #131c31; border: 1px solid #2b3b5e; border-radius: 10px; padding: 14px; }
    .kpi .val { font-size: 20px; font-weight: bold; margin-top: 6px; color: #38bdf8; }
    .tag-obs { display: inline-block; background: #064e3b; color: #6ee7b7; padding: 4px 8px; border-radius: 6px; font-size: 12px; font-weight: bold; }
    .tag-inf { display: inline-block; background: #78350f; color: #fcd34d; padding: 4px 8px; border-radius: 6px; font-size: 12px; font-weight: bold; }
    table { width: 100%; border-collapse: collapse; margin-top: 10px; font-size: 14px; }
    th, td { border-bottom: 1px solid #243049; padding: 10px; text-align: left; }
    th { color: #93c5fd; }
  </style>
</head>
<body>
  <div class="container">
    <div class="top">
      <div>
        <h1 style="margin:0;">SenseFusion — Missing-Sensor Intelligence</h1>
        <div style="color:#94a3b8; font-size:14px; margin-top:4px;">Challenge SNH-AI-04 | Smart Machine & Environment Health Monitor</div>
      </div>
      <div class="badge" id="modeBadge">MODE: LOADING...</div>
    </div>

    <div class="presets">
      <button class="btn-preset" onclick="applyPreset('normal')">1. All Sensors Active</button>
      <button class="btn-preset" onclick="applyPreset('cam_fail')">2. Camera Missing + Audio Noisy</button>
      <button class="btn-preset" onclick="applyPreset('two_fail')">3. Two Sensors Missing</button>
      <button class="btn-preset" onclick="applyPreset('recalibrate')">4. Restore & Recalibrate</button>
    </div>

    <form id="sensorForm">
      <div class="grid-3">
        <div class="card">
          <h3 style="margin-top:0;">Camera / Visual (0–100)</h3>
          <label>Reading</label>
          <input type="number" step="0.1" id="cam_val" value="84" />
          <label>Sensor State</label>
          <select id="cam_status">
            <option value="active" selected>Active</option>
            <option value="noisy">Noisy</option>
            <option value="missing">Missing (Disconnected)</option>
          </select>
        </div>

        <div class="card">
          <h3 style="margin-top:0;">Audio / Acoustic (0–100)</h3>
          <label>Reading</label>
          <input type="number" step="0.1" id="aud_val" value="78" />
          <label>Sensor State</label>
          <select id="aud_status">
            <option value="active" selected>Active</option>
            <option value="noisy">Noisy</option>
            <option value="missing">Missing (Disconnected)</option>
          </select>
        </div>

        <div class="card">
          <h3 style="margin-top:0;">Vibration / IoT (0–20 mm/s)</h3>
          <label>Reading</label>
          <input type="number" step="0.1" id="vib_val" value="6.5" />
          <label>Sensor State</label>
          <select id="vib_status">
            <option value="active" selected>Active</option>
            <option value="noisy">Noisy</option>
            <option value="missing">Missing (Disconnected)</option>
          </select>
        </div>
      </div>

      <button type="submit" class="btn-run">Run Fusion & Uncertainty Analysis</button>
    </form>

    <div class="kpi-bar" style="margin-top:20px;">
      <div class="kpi">
        <div>System Verdict</div>
        <div class="val" id="verdictVal">-</div>
      </div>
      <div class="kpi">
        <div>Overall Confidence</div>
        <div class="val" id="confVal">-</div>
      </div>
      <div class="kpi">
        <div>Overall Uncertainty</div>
        <div class="val" id="uncVal">-</div>
      </div>
      <div class="kpi">
        <div>Fused Health Index</div>
        <div class="val" id="idxVal">-</div>
      </div>
    </div>

    <div class="grid-3" id="sensorCards"></div>

    <div class="card">
      <h3 style="margin-top:0;">Reasoning & Recalibration Audit Log</h3>
      <table>
        <thead>
          <tr>
            <th>Time</th>
            <th>System Mode</th>
            <th>Sensor Snapshot</th>
            <th>Confidence</th>
            <th>Uncertainty</th>
            <th>Verdict</th>
          </tr>
        </thead>
        <tbody id="historyBody"></tbody>
      </table>
    </div>
  </div>

  <script>
    function applyPreset(type) {
      if (type === "normal") {
        cam_val.value = 84; cam_status.value = "active";
        aud_val.value = 78; aud_status.value = "active";
        vib_val.value = 6.5; vib_status.value = "active";
      } else if (type === "cam_fail") {
        cam_val.value = 0; cam_status.value = "missing";
        aud_val.value = 82; aud_status.value = "noisy";
        vib_val.value = 7.2; vib_status.value = "active";
      } else if (type === "two_fail") {
        cam_val.value = 0; cam_status.value = "missing";
        aud_val.value = 0; aud_status.value = "missing";
        vib_val.value = 8.0; vib_status.value = "active";
      } else if (type === "recalibrate") {
        cam_val.value = 86; cam_status.value = "active";
        aud_val.value = 79; aud_status.value = "active";
        vib_val.value = 6.4; vib_status.value = "active";
      }
      runAnalysis();
    }

    async function runAnalysis() {
      const payload = {
        cam_val: cam_val.value, cam_status: cam_status.value,
        aud_val: aud_val.value, aud_status: aud_status.value,
        vib_val: vib_val.value, vib_status: vib_status.value,
      };
      const res = await fetch("/api/fuse", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload)
      });
      const data = await res.json();

      modeBadge.textContent = "MODE: " + data.system_mode;
      verdictVal.textContent = data.verdict;
      confVal.textContent = data.overall_confidence + "%";
      uncVal.textContent = data.overall_uncertainty + "%";
      idxVal.textContent = data.fused_index + " / 100";

      const cardsDiv = document.getElementById("sensorCards");
      cardsDiv.innerHTML = "";
      for (const key of ["camera", "audio", "vibration"]) {
        const s = data.sensors[key];
        const tagClass = s.source.startsWith("AI-INFERRED") ? "tag-inf" : "tag-obs";
        cardsDiv.innerHTML += `
          <div class="card">
            <div style="display:flex; justify-content:space-between; align-items:center;">
              <strong>${s.name}</strong>
              <span class="${tagClass}">${s.source}</span>
            </div>
            <div style="font-size:24px; font-weight:bold; margin:10px 0;">${s.value}</div>
            <div style="font-size:13px; color:#cbd5e1;">State: <b>${s.status}</b> | Confidence: <b>${s.confidence}%</b> | Uncertainty: <b>${s.uncertainty}%</b></div>
            <div style="font-size:12px; color:#94a3b8; margin-top:8px;">${s.note}</div>
          </div>
        `;
      }

      const tbody = document.getElementById("historyBody");
      tbody.innerHTML = data.history.map(h => `
        <tr>
          <td>${h.time}</td>
          <td>${h.mode}</td>
          <td>${h.summary}</td>
          <td>${h.confidence}%</td>
          <td>${h.uncertainty}%</td>
          <td>${h.verdict}</td>
        </tr>
      `).join("");
    }

    document.getElementById("sensorForm").addEventListener("submit", (e) => {
      e.preventDefault();
      runAnalysis();
    });

    runAnalysis();
  </script>
</body>
</html>
"""


@app.route("/")
def index():
    return render_template_string(HTML_TEMPLATE)


@app.route("/api/fuse", methods=["POST"])
def api_fuse():
    d = request.get_json(force=True)
    out = fuse_sensors(
        d.get("cam_val", 80),
        d.get("cam_status", "active"),
        d.get("aud_val", 75),
        d.get("aud_status", "active"),
        d.get("vib_val", 6.0),
        d.get("vib_status", "active"),
    )
    return jsonify(out)


if __name__ == "__main__":
    app.run(debug=True, port=5000)