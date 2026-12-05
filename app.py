from flask import Flask, render_template_string, request, jsonify
from fusion_engine import evaluate_fusion, reset_engine_state
from audit_logger import record_event, fetch_events, reset_events

app = Flask(__name__)

record_event("BOOT", "SenseFusion (SNH-AI-04 | SNH-7K2MQ) ready.")

PAGE_HTML = """
<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>SenseFusion | SNH-AI-04</title>
  <style>
    * { box-sizing: border-box; font-family: "Segoe UI", Arial, sans-serif; }
    body { margin: 0; background: #0b1120; color: #e2e8f0; padding: 24px; }
    .wrap { max-width: 1120px; margin: 0 auto; }
    .top { display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 12px; margin-bottom: 18px; }
    .pill { background: #172554; border: 1px solid #1d4ed8; color: #93c5fd; padding: 6px 14px; border-radius: 999px; font-size: 13px; }
    .sub { color: #94a3b8; font-size: 13px; margin-top: 4px; }
    .presets { display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 16px; }
    .grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(340px, 1fr)); gap: 16px; }
    .panel { background: #111827; border: 1px solid #1f2937; border-radius: 14px; padding: 18px; }
    h1 { margin: 0; font-size: 24px; }
    h2 { margin: 0 0 12px 0; font-size: 17px; color: #f8fafc; }
    label { display: block; font-size: 12px; color: #cbd5e1; margin-top: 10px; }
    input, select { width: 100%; margin-top: 4px; padding: 8px 10px; border-radius: 8px; border: 1px solid #374151; background: #0b1120; color: #f9fafb; }
    .two { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }
    .actions { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 16px; }
    button { border: none; border-radius: 8px; padding: 9px 14px; font-size: 13px; font-weight: 600; cursor: pointer; }
    .p-btn { background: #2563eb; color: #fff; }
    .s-btn { background: #1f2937; color: #e5e7eb; border: 1px solid #374151; }
    .w-btn { background: #d97706; color: #fff; }
    .e-btn { background: #059669; color: #fff; }
    .score { font-size: 30px; font-weight: 700; color: #38bdf8; margin: 6px 0; }
    .meter-box { margin-top: 10px; }
    .meter-head { display: flex; justify-content: space-between; font-size: 12px; margin-bottom: 4px; }
    .track { height: 9px; background: #0b1120; border-radius: 999px; overflow: hidden; }
    .fill-c { height: 100%; background: #10b981; width: 0%; transition: width 0.25s; }
    .fill-u { height: 100%; background: #f59e0b; width: 0%; transition: width 0.25s; }
    .note { margin-top: 12px; padding: 10px 12px; background: #0b1120; border-left: 3px solid #38bdf8; border-radius: 8px; font-size: 13px; }
    .logs { max-height: 230px; overflow-y: auto; font-size: 13px; }
    .log-row { padding: 8px 4px; border-bottom: 1px solid #1f2937; }
    .badge { display: inline-block; background: #1e293b; color: #fde68a; padding: 2px 8px; border-radius: 6px; font-size: 11px; margin-right: 6px; }
    pre { margin-top: 12px; background: #0b1120; padding: 12px; border-radius: 10px; font-size: 12px; color: #6ee7b7; max-height: 210px; overflow: auto; }
  </style>
</head>
<body>
  <div class="wrap">
    <div class="top">
      <div>
        <h1>SenseFusion — Missing-Sensor Intelligence</h1>
        <div class="sub">Track 1 (AI) • Project: SNH-AI-04 • Reg ID: SNH-7K2MQ • Divya Rajendraprasad Sharma</div>
      </div>
      <div class="pill">Local Runtime • 127.0.0.1:5000</div>
    </div>

    <div class="presets">
      <button class="s-btn" onclick="applyPreset('nominal')">1. Nominal Fusion</button>
      <button class="s-btn" onclick="applyPreset('missing_cam')">2. Camera Missing</button>
      <button class="s-btn" onclick="applyPreset('noisy_pair')">3. Audio & Vibration Noisy</button>
      <button class="s-btn" onclick="applyPreset('fallback')">4. Multi-Sensor Fallback</button>
    </div>

    <div class="grid">
      <div class="panel">
        <h2>Telemetry Inputs</h2>
        <div class="two">
          <div>
            <label>Camera Score (0–100)</label>
            <input id="cam_val" type="number" step="0.1" value="30" />
          </div>
          <div>
            <label>Camera State</label>
            <select id="cam_status">
              <option value="active" selected>active</option>
              <option value="noisy">noisy</option>
              <option value="missing">missing</option>
            </select>
          </div>
        </div>

        <div class="two">
          <div>
            <label>Audio Score (0–100)</label>
            <input id="aud_val" type="number" step="0.1" value="26" />
          </div>
          <div>
            <label>Audio State</label>
            <select id="aud_status">
              <option value="active" selected>active</option>
              <option value="noisy">noisy</option>
              <option value="missing">missing</option>
            </select>
          </div>
        </div>

        <div class="two">
          <div>
            <label>Vibration Raw (0–20)</label>
            <input id="vib_val" type="number" step="0.1" value="5.0" />
          </div>
          <div>
            <label>Vibration State</label>
            <select id="vib_status">
              <option value="active" selected>active</option>
              <option value="noisy">noisy</option>
              <option value="missing">missing</option>
            </select>
          </div>
        </div>

        <div class="actions">
          <button class="p-btn" onclick="runEval()">Run Fusion</button>
          <button class="w-btn" onclick="resetAll()">Recalibrate & Reset</button>
          <button class="e-btn" onclick="downloadJson()">Export JSON</button>
        </div>
      </div>

      <div class="panel">
        <h2>Reliability & Verdict</h2>
        <div class="score" id="score_out">--</div>
        <div id="mode_out">Verdict: -- | Mode: --</div>
        <div class="sub" id="meta_out" style="margin-top: 6px;">Divergence: -- | Recalibrate: --</div>

        <div class="meter-box">
          <div class="meter-head"><span>Confidence</span><span id="conf_txt">--%</span></div>
          <div class="track"><div class="fill-c" id="conf_bar"></div></div>
        </div>

        <div class="meter-box">
          <div class="meter-head"><span>Uncertainty</span><span id="unc_txt">--%</span></div>
          <div class="track"><div class="fill-u" id="unc_bar"></div></div>
        </div>

        <div class="note" id="exp_out">Explanation: --</div>
        <pre id="json_out">{}</pre>
      </div>
    </div>

    <div class="panel" style="margin-top: 16px;">
      <h2>Audit Log</h2>
      <div class="logs" id="logs_out">Loading...</div>
    </div>
  </div>

  <script>
    let lastResponse = {};

    function applyPreset(name) {
      if (name === 'nominal') {
        cam_val.value = 30; cam_status.value = 'active';
        aud_val.value = 26; aud_status.value = 'active';
        vib_val.value = 5.0; vib_status.value = 'active';
      } else if (name === 'missing_cam') {
        cam_val.value = 0; cam_status.value = 'missing';
        aud_val.value = 42; aud_status.value = 'active';
        vib_val.value = 8.5; vib_status.value = 'active';
      } else if (name === 'noisy_pair') {
        cam_val.value = 34; cam_status.value = 'active';
        aud_val.value = 88; aud_status.value = 'noisy';
        vib_val.value = 17.5; vib_status.value = 'noisy';
      } else if (name === 'fallback') {
        cam_val.value = 0; cam_status.value = 'missing';
        aud_val.value = 0; aud_status.value = 'missing';
        vib_val.value = 18.0; vib_status.value = 'noisy';
      }
      runEval();
    }

    async function runEval() {
      const body = {
        cam_val: cam_val.value,
        cam_status: cam_status.value,
        aud_val: aud_val.value,
        aud_status: aud_status.value,
        vib_val: vib_val.value,
        vib_status: vib_status.value
      };
      const resp = await fetch('/api/fuse', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body)
      });
      const data = await resp.json();
      lastResponse = data;
      paintResult(data.result);
      paintLogs(data.events);
    }

    async function resetAll() {
      const resp = await fetch('/api/recalibrate', { method: 'POST' });
      const data = await resp.json();
      paintLogs(data.events);
      runEval();
    }

    function downloadJson() {
      const blob = new Blob([JSON.stringify(lastResponse, null, 2)], { type: 'application/json' });
      const url = URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url;
      link.download = 'sensefusion_SNH-AI-04_report.json';
      link.click();
      URL.revokeObjectURL(url);
    }

    function paintResult(r) {
      score_out.innerText = r.risk_score + " / 100";
      mode_out.innerText = `Verdict: ${r.verdict} | Mode: ${r.mode}`;
      meta_out.innerText = `Divergence: ${r.divergence} | Recalibrate: ${r.needs_recalibration ? 'YES' : 'NO'}`;
      conf_txt.innerText = r.confidence + "%";
      unc_txt.innerText = r.uncertainty + "%";
      conf_bar.style.width = r.confidence + "%";
      unc_bar.style.width = r.uncertainty + "%";
      exp_out.innerText = "Root Cause: " + r.explanation;
      json_out.innerText = JSON.stringify(r, null, 2);
    }

    function paintLogs(events) {
      if (!events || !events.length) {
        logs_out.innerHTML = "<div class='sub'>No events recorded.</div>";
        return;
      }
      logs_out.innerHTML = events.map(e => `
        <div class="log-row">
          <span class="badge">${e.time}</span>
          <span class="badge">${e.category}</span>
          <span>${e.detail}</span>
        </div>
      `).join('');
    }

    runEval();
  </script>
</body>
</html>
"""


@app.route("/")
def home():
    return render_template_string(PAGE_HTML)


@app.route("/api/fuse", methods=["POST"])
def api_fuse():
    payload = request.get_json(force=True)
    result = evaluate_fusion(
        payload.get("cam_val", 0),
        payload.get("cam_status", "active"),
        payload.get("aud_val", 0),
        payload.get("aud_status", "active"),
        payload.get("vib_val", 0),
        payload.get("vib_status", "active"),
    )
    record_event(
        "FUSION",
        f"Score={result['risk_score']} ({result['verdict']}) | {result['mode']} | Conf={result['confidence']}% | Div={result['divergence']}",
    )
    return jsonify({"result": result, "events": fetch_events()})


@app.route("/api/recalibrate", methods=["POST"])
def api_recalibrate():
    reset_engine_state()
    reset_events()
    ev = record_event("RECALIBRATE", "Engine weights/EWMA and audit log reset.")
    return jsonify({"status": "ok", "event": ev, "events": fetch_events()})


@app.route("/api/events", methods=["GET"])
def api_events():
    return jsonify({"events": fetch_events()})


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)
