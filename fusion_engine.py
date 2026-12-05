from datetime import datetime
import math

MODALITY_WEIGHTS = {
    "camera": 0.40,
    "audio": 0.30,
    "vibration": 0.30,
}

# Cross-sensor correlation weights used when a sensor is missing or noisy
CROSS_SENSOR_MAP = {
    "camera": {"audio": 0.94, "vibration": 0.89},
    "audio": {"camera": 0.96, "vibration": 0.91},
    "vibration": {"camera": 0.88, "audio": 0.92},
}

EWMA_ALPHA = 0.35

_STATE = {
    "camera": {"ewma": 28.0, "var": 25.0},
    "audio": {"ewma": 26.0, "var": 25.0},
    "vibration": {"ewma": 25.0, "var": 25.0},
}


def reset_engine_state():
    _STATE["camera"] = {"ewma": 28.0, "var": 25.0}
    _STATE["audio"] = {"ewma": 26.0, "var": 25.0}
    _STATE["vibration"] = {"ewma": 25.0, "var": 25.0}


def _clamp(value, low=0.0, high=100.0):
    return max(low, min(high, float(value)))


def normalize_inputs(cam_val, aud_val, vib_val):
    return {
        "camera": round(_clamp(cam_val, 0.0, 100.0), 2),
        "audio": round(_clamp(aud_val, 0.0, 100.0), 2),
        "vibration": round(_clamp(float(vib_val) * 5.0, 0.0, 100.0), 2),
    }


def _update_tracker(sensor, score):
    rec = _STATE[sensor]
    sigma = max(2.0, math.sqrt(rec["var"]))
    z_score = round(abs(score - rec["ewma"]) / sigma, 2)
    outlier = z_score >= 2.5

    delta = score - rec["ewma"]
    next_ewma = round(rec["ewma"] + EWMA_ALPHA * delta, 2)
    next_var = round((1.0 - EWMA_ALPHA) * (rec["var"] + EWMA_ALPHA * (delta ** 2)), 2)

    rec["ewma"] = next_ewma
    rec["var"] = _clamp(next_var, 4.0, 400.0)

    return {
        "ewma": next_ewma,
        "z_score": z_score,
        "outlier": outlier,
    }


def _infer_from_peers(target, healthy_sensors, norm_scores):
    if not healthy_sensors:
        return 50.0, "Neutral prior (no healthy peer sensors available)"

    preds = []
    used = []
    for peer in healthy_sensors:
        factor = CROSS_SENSOR_MAP[target].get(peer, 0.90)
        preds.append(_clamp(norm_scores[peer] * factor, 0.0, 100.0))
        used.append(f"{peer}*{factor}")

    est = round(sum(preds) / len(preds), 2)
    return est, f"Inferred from {', '.join(used)}"


def evaluate_fusion(cam_val, cam_status, aud_val, aud_status, vib_val, vib_status):
    statuses = {
        "camera": cam_status if cam_status in ("active", "noisy", "missing") else "missing",
        "audio": aud_status if aud_status in ("active", "noisy", "missing") else "missing",
        "vibration": vib_status if vib_status in ("active", "noisy", "missing") else "missing",
    }

    norm_scores = normalize_inputs(cam_val, aud_val, vib_val)

    healthy = []
    noisy = []
    missing = []
    sensor_report = {}

    for s in ("camera", "audio", "vibration"):
        st = statuses[s]
        tracker = _update_tracker(s, norm_scores[s])
        sensor_report[s] = {
            "status": st,
            "normalized_score": norm_scores[s],
            **tracker,
        }
        if st == "active":
            healthy.append(s)
        elif st == "noisy":
            noisy.append(s)
        else:
            missing.append(s)

    final_scores = {}
    weights = {}
    reconstructions = {}
    weighted_total = 0.0
    weight_total = 0.0

    for s, base_w in MODALITY_WEIGHTS.items():
        st = statuses[s]
        if st == "active":
            damp = 0.72 if sensor_report[s]["outlier"] else 1.0
            val = norm_scores[s]
            w = round(base_w * damp, 4)
            final_scores[s] = val
            weights[s] = w
            if sensor_report[s]["outlier"]:
                reconstructions[s] = {
                    "value": val,
                    "basis": f"Outlier-damped active signal (z={sensor_report[s]['z_score']})",
                }
        elif st == "noisy":
            peer_est, basis = _infer_from_peers(s, healthy, norm_scores)
            val = round(_clamp(0.35 * norm_scores[s] + 0.65 * peer_est, 0.0, 100.0), 2)
            w = round(base_w * 0.45, 4)
            final_scores[s] = val
            weights[s] = w
            reconstructions[s] = {
                "value": val,
                "basis": f"35% noisy + 65% {basis}",
            }
        else:
            peer_est, basis = _infer_from_peers(s, healthy, norm_scores)
            val = round(_clamp(peer_est, 0.0, 100.0), 2)
            w = round(base_w * (0.30 if healthy else 0.10), 4)
            final_scores[s] = val
            weights[s] = w
            reconstructions[s] = {
                "value": val,
                "basis": basis,
            }

        weighted_total += val * w
        weight_total += w

    risk_score = round(weighted_total / weight_total, 2) if weight_total > 0 else 50.0

    # Cross-sensor disagreement (RMSE around mean effective score)
    vals = list(final_scores.values())
    avg_val = sum(vals) / len(vals)
    divergence = round(math.sqrt(sum((x - avg_val) ** 2 for x in vals) / len(vals)), 2)

    # Confidence & Uncertainty
    outliers = [s for s in healthy if sensor_report[s]["outlier"]]
    conf = 97.0 - (len(noisy) * 14.0) - (len(missing) * 23.0) - (len(outliers) * 8.0) - min(15.0, divergence * 0.35)
    if not healthy:
        conf = 18.0
    confidence = round(_clamp(conf, 15.0, 99.0), 1)
    uncertainty = round(100.0 - confidence, 1)

    # System mode & recalibration flag
    if len(missing) >= 2 or confidence < 50.0:
        mode = "SAFE FALLBACK MODE"
        needs_recalibration = True
    elif missing or noisy or outliers or divergence > 20.0:
        mode = "DEGRADED INFERENCE MODE"
        needs_recalibration = True
    else:
        mode = "FULL NOMINAL FUSION"
        needs_recalibration = False

    # Risk verdict
    if risk_score >= 72.0:
        verdict = "CRITICAL ANOMALY"
    elif risk_score >= 42.0:
        verdict = "ELEVATED WARNING"
    else:
        verdict = "NORMAL / SAFE"

    # Dominant contributor & explanation
    contrib = {s: (final_scores[s] * weights[s]) / weight_total for s in final_scores}
    top_sensor = max(contrib, key=contrib.get)

    if missing:
        explanation = f"Missing {missing} reconstructed via peer fusion; '{top_sensor}' drives current risk."
    elif noisy:
        explanation = f"Noisy {noisy} down-weighted with peer inference; '{top_sensor}' drives current risk."
    elif outliers:
        explanation = f"Drift/outlier flagged on {outliers}; '{top_sensor}' leads fused risk."
    else:
        explanation = f"All sensors operating nominally; '{top_sensor}' is the top risk contributor."

    return {
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "project_id": "SNH-AI-04",
        "registration_id": "SNH-7K2MQ",
        "risk_score": risk_score,
        "verdict": verdict,
        "confidence": confidence,
        "uncertainty": uncertainty,
        "divergence": divergence,
        "mode": mode,
        "needs_recalibration": needs_recalibration,
        "explanation": explanation,
        "healthy_sensors": healthy,
        "noisy_sensors": noisy,
        "missing_sensors": missing,
        "final_scores": final_scores,
        "weights": weights,
        "reconstructions": reconstructions,
        "sensor_report": sensor_report,
    }