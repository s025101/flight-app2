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
    
    for item in data_list:
        flight = item.get('flight') or {}
        
        # 時刻情報の取得（出発便か到着便かで判定を切り替え）
        time_info = flight.get('time') or {}
        scheduled_info = time_info.get('scheduled') or {}
        schedule_time = scheduled_info.get('departure' if flight_type == 'departure' else 'arrival')
        
        if not schedule_time:
            continue
            
        estimated_info = time_info.get('estimated') or {}
        estimated_time = estimated_info.get('departure' if flight_type == 'departure' else 'arrival')
        if estimated_time == schedule_time:
            estimated_time = None
        
        # 目的地/出発地情報の取得
        # 出発便の場合はdestination(行先)、到着便の場合はorigin(出発地)を取得
        airport_target = flight.get('airport', {}).get('destination' if flight_type == 'departure' else 'origin')
        
        if airport_target:
            target_name = airport_target.get('name', '')
            city = airport_target.get('position', {}).get('region', {}).get('city')
            if not city:
                city = target_name
            dest_sub = airport_target.get('code', {}).get('iata', '')
            dest_country = airport_target.get('position', {}).get('country', {}).get('code', '')
        else:
            city = "Unknown"
            dest_sub = ""
            dest_country = ""
            
        # 航空会社情報
        airline = flight.get('airline')
        if airline:
            airline_name = airline.get('name', '')
            airline_code = airline.get('code', {}).get('iata', '')
        else:
            airline_name = "Unknown"
            airline_code = ""
            
        # 機種情報の取得（機材名 & 機種コード）
        aircraft_info = flight.get('aircraft') or {}
        model_info = aircraft_info.get('model') or {}
        aircraft_name = model_info.get('text', '')  # 例: "Boeing 787-9 Dreamliner"
        aircraft_code = model_info.get('code', '')  # 例: "B789"
            
        # 便名 & コードシェア
        identification = flight.get('identification') or {}
        number_info = identification.get('number') or {}
        flight_num = number_info.get('default')
        
        codeshares = identification.get('codeshare')
        codeshare_num = codeshares[0] if codeshares and len(codeshares) > 0 else None
        
        # ターミナル & ゲート情報（自空港側の情報を取得）
        my_airport_info = flight.get('airport', {}).get('origin' if flight_type == 'departure' else 'destination')
        if my_airport_info and 'info' in my_airport_info:
            terminal = my_airport_info['info'].get('terminal', '')
            gate = my_airport_info['info'].get('gate', '')
        else:
            terminal = ''
            gate = ''
            
        # ステータス判定
        status_text = "ON TIME"
        if estimated_time and estimated_time > schedule_time + 300: # 5分以上の遅延
            status_text = "DELAYED"
            
        status_info = flight.get('status') or {}
        fr_status = status_info.get('text') or ''
        if "Boarding" in fr_status:
            status_text = "BOARDING"
        elif "Departed" in fr_status or "Landed" in fr_status:
            status_text = "DEPARTED" if flight_type == 'departure' else "ARRIVED"
        elif "Canceled" in fr_status:
            status_text = "CANCELED"
            
        flights_list.append({
            "id": identification.get('id') or flight_num,
            "scheduleTime": schedule_time, # Unix timestamp
            "estimatedTime": estimated_time, # Unix timestamp or None
            "destination": city,
            "destinationSub": dest_sub,
            "destinationCountry": dest_country,
            "airline": {
                "name": airline_name,
                "code": airline_code
            },
            "flightNumber": flight_num,
            "codeshareNumber": codeshare_num,
            "aircraft": aircraft_name,       # 追加：機材名
            "aircraftCode": aircraft_code,   # 追加：機種コード
            "terminal": f"T{terminal}" if terminal else "",
            "gate": gate or "",
            "status": status_text
        })
        
    return flights_list

def fetch_flights(airport_code="HND", flight_type="departures"):
    fr_api = FlightRadar24API()
    try:
        airport_details = fr_api.get_airport_details(airport_code)
    except Exception as e:
        print(json.dumps([]))
        return

    # データ構造のチェック
    if 'airport' not in airport_details or 'pluginData' not in airport_details['airport']:
        print(json.dumps([]))
        return

    schedule = airport_details['airport']['pluginData'].get('schedule', {})
    
    # departures か arrivals のデータを抽出
    type_key = "departures" if flight_type.startswith("dep") else "arrivals"
    raw_data = schedule.get(type_key, {}).get('data', [])
    
    # 整形処理を実施
    singular_type = "departure" if type_key == "departures" else "arrival"
    formatted_data = format_flights(raw_data, singular_type)
    
    # JSONのみを出力
    print(json.dumps(formatted_data))

if __name__ == "__main__":
    airport = sys.argv[1] if len(sys.argv) > 1 else "HND"
    mode = sys.argv[2] if len(sys.argv) > 2 else "departures"
    fetch_flights(airport, mode)
