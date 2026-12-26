import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path

AIRPORT_TO_IATA = {
    "羽田": "HND",
    "成田": "NRT",
    "伊丹": "ITM",
    "関西": "KIX",
    "中部": "NGO",
    "新千歳": "CTS",
    "福岡": "FUK",
    "那覇": "OKA",
}

def pick_best_flight(flights, target_gate=""):
    if not flights:
        return None
    now_ts = datetime.now().timestamp()
    target_gate_norm = (target_gate or "").strip().upper()

    # 1. ゲート一致を優先（現在時刻から大きく外れない範囲）
    if target_gate_norm:
        gate_matches = [
            f for f in flights
            if (f.get("gate") or "").strip().upper() == target_gate_norm
        ]
        if gate_matches:
            return min(gate_matches, key=lambda f: abs((f.get("scheduleTime") or now_ts) - now_ts))

    # 2. 見つからなければ現在時刻に最も近い便へフォールバック
    upcoming = [f for f in flights if (f.get("scheduleTime") or 0) >= now_ts - 600]
    pool = upcoming or flights
    return min(pool, key=lambda f: abs((f.get("scheduleTime") or now_ts) - now_ts))

@app.route('/api/fetch-live-flight', methods=['POST'])
def fetch_live_flight():
    req = request.get_json(silent=True) or {}
    airport_input = (req.get("airport") or "羽田").strip()
    gate = (req.get("gate") or flight_data.get("gate") or "").strip()
    iata = AIRPORT_TO_IATA.get(airport_input, airport_input.upper())

    script_path = Path(__file__).resolve().parent / "python_scripts" / "fetch_flights.py"
    proc = subprocess.run(
        [sys.executable, str(script_path), iata, "departures"],
        capture_output=True,
        text=True,
        timeout=20,
    )
    if proc.returncode != 0:
        return jsonify({"status": "error", "message": "取得コマンドが失敗しました"}), 500

    flights = json.loads(proc.stdout or "[]")
    picked = pick_best_flight(flights, gate)
    if not picked:
        return jsonify({"status": "error", "message": "該当する便が見つかりませんでした"}), 404

    sched_dt = datetime.fromtimestamp(picked["scheduleTime"])
    est_ts = picked.get("estimatedTime")
    est_dt = datetime.fromtimestamp(est_ts) if est_ts else None

    cs_num = picked.get("codeshareNumber") or ""
    cs_airline = "".join(ch for ch in cs_num[:3] if ch.isalpha())

    flight_data.update({
        "gate": picked.get("gate") or gate,
        "destination_ja": picked.get("destination") or flight_data["destination_ja"],
        "destination_en": picked.get("destinationSub") or flight_data["destination_en"],
        "airline_code": (picked.get("airline") or {}).get("code") or "",
        "flight_no": picked.get("flightNumber") or "",
        "co_airline_code": cs_airline,
        "co_flight_no": cs_num,
        "departure_time": sched_dt.strftime("%-H:%M") if sys.platform != "win32" else sched_dt.strftime("%#H:%M"),
        "changed_time": est_dt.strftime("%-H:%M") if (est_dt and sys.platform != "win32") else (est_dt.strftime("%#H:%M") if est_dt else ""),
        "title_en": picked.get("status") or "ON TIME",
    })
    return jsonify({"status": "ok", "matched_gate": picked.get("gate", ""), "data": flight_data})
