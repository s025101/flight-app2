#!/usr/bin/env python3
import json
import sys
import warnings

# Suppress DeprecationWarnings from FlightRadarAPI
warnings.filterwarnings("ignore", category=DeprecationWarning)

try:
    from FlightRadarAPI import FlightRadar24API
except ImportError:
    from FlightRadar24 import FlightRadar24API


def format_flights(data_list, flight_type):
    flights_list = []

    for item in data_list or []:
        flight = (item or {}).get("flight") or {}

        # 時刻情報の取得（出発便か到着便かで判定を切り替え）
        time_info = flight.get("time") or {}
        scheduled_info = time_info.get("scheduled") or {}
        schedule_time = scheduled_info.get(
            "departure" if flight_type == "departure" else "arrival"
        )

        if not schedule_time:
            continue

        estimated_info = time_info.get("estimated") or {}
        estimated_time = estimated_info.get(
            "departure" if flight_type == "departure" else "arrival"
        )
        if estimated_time == schedule_time:
            estimated_time = None

        # 目的地/出発地情報の取得
        airport_dict = flight.get("airport") or {}
        airport_target = airport_dict.get(
            "destination" if flight_type == "departure" else "origin"
        )

        if airport_target:
            target_name = airport_target.get("name", "")
            position = airport_target.get("position") or {}
            region = position.get("region") or {}
            city = region.get("city") or target_name
            dest_sub = (airport_target.get("code") or {}).get("iata", "")
            dest_country = (position.get("country") or {}).get("code", "")
        else:
            city = "Unknown"
            dest_sub = ""
            dest_country = ""

        # 航空会社情報
        airline = flight.get("airline") or {}
        if airline:
            airline_name = airline.get("name", "")
            airline_code = (airline.get("code") or {}).get("iata", "")
        else:
            airline_name = "Unknown"
            airline_code = ""

        # 機種情報の取得（機材名 & 機種コード）
        aircraft_info = flight.get("aircraft") or {}
        model_info = aircraft_info.get("model") or {}
        aircraft_name = model_info.get("text", "")
        aircraft_code = model_info.get("code", "")

        # 便名 & コードシェア
        identification = flight.get("identification") or {}
        number_info = identification.get("number") or {}
        flight_num = number_info.get("default")

        codeshares = identification.get("codeshare")
        codeshare_num = (
            codeshares[0] if isinstance(codeshares, list) and len(codeshares) > 0 else None
        )

        # ターミナル & ゲート情報（自空港側の情報を取得）
        my_airport_info = airport_dict.get(
            "origin" if flight_type == "departure" else "destination"
        )
        if my_airport_info and isinstance(my_airport_info.get("info"), dict):
            info = my_airport_info["info"]
            terminal = info.get("terminal", "")
            gate = info.get("gate", "")
        else:
            terminal = ""
            gate = ""

        # ステータス判定
        status_text = "ON TIME"
        if estimated_time and estimated_time > schedule_time + 300:
            status_text = "DELAYED"

        status_info = flight.get("status") or {}
        fr_status = status_info.get("text") or ""
        if "Boarding" in fr_status:
            status_text = "BOARDING"
        elif "Departed" in fr_status or "Landed" in fr_status:
            status_text = "DEPARTED" if flight_type == "departure" else "ARRIVED"
        elif "Canceled" in fr_status:
            status_text = "CANCELED"

        flights_list.append({
            "id": identification.get("id") or flight_num,
            "scheduleTime": schedule_time,
            "estimatedTime": estimated_time,
            "destination": city,
            "destinationSub": dest_sub,
            "destinationCountry": dest_country,
            "airline": {
                "name": airline_name,
                "code": airline_code,
            },
            "flightNumber": flight_num,
            "codeshareNumber": codeshare_num,
            "aircraft": aircraft_name,
            "aircraftCode": aircraft_code,
            "terminal": f"T{terminal}" if terminal else "",
            "gate": gate or "",
            "status": status_text,
        })

    return flights_list


def fetch_flights(airport_code="HND", flight_type="departures"):
    fr_api = FlightRadar24API()
    try:
        airport_details = fr_api.get_airport_details(airport_code)
    except Exception as e:
        print(f"get_airport_details error: {e}", file=sys.stderr)
        print("[]")
        return

    airport = (airport_details or {}).get("airport") or {}
    plugin_data = airport.get("pluginData") or {}
    schedule = plugin_data.get("schedule") or {}

    type_key = "departures" if flight_type.startswith("dep") else "arrivals"
    raw_data = ((schedule.get(type_key) or {}).get("data")) or []

    singular_type = "departure" if type_key == "departures" else "arrival"
    formatted_data = format_flights(raw_data, singular_type)

    print(json.dumps(formatted_data))


if __name__ == "__main__":
    airport = sys.argv[1] if len(sys.argv) > 1 else "HND"
    mode = sys.argv[2] if len(sys.argv) > 2 else "departures"
    fetch_flights(airport, mode)
