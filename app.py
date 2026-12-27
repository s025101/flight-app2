from flask import Flask, render_template, jsonify, request
import requests
import json
import subprocess
import sys
import re
from datetime import datetime, timezone, timedelta
from pathlib import Path

app = Flask(__name__, static_folder='web', static_url_path='/web')

JST = timezone(timedelta(hours=9))

# 空港名（日本語）→ IATAコード変換マップ（自動取得用）
AIRPORT_TO_IATA = {
    # 北海道
    "新千歳": "CTS", "函館": "HKD", "旭川": "AKJ", "釧路": "KUH",
    "帯広": "OBO", "女満別": "MMB", "稚内": "WKJ", "中標津": "SHB",
    "紋別": "MBE", "奥尻": "OIR", "利尻": "RIS", "札幌丘珠": "OKD", "丘珠": "OKD",
    # 東北
    "青森": "AOJ", "三沢": "MSJ", "花巻": "HNA", "仙台": "SDJ",
    "秋田": "AXT", "大館能代": "ONJ", "山形": "GAJ", "庄内": "SYO", "福島": "FKS",
    # 関東・甲信越
    "羽田": "HND", "東京（羽田）": "HND", "成田": "NRT", "東京（成田）": "NRT",
    "茨城": "IBR", "大島": "OIM", "八丈島": "HAC", "三宅島": "MYE",
    "新潟": "KIJ", "松本": "MMJ",
    # 中部・北陸
    "中部": "NGO", "名古屋（中部）": "NGO", "小牧": "NKM", "名古屋（小牧）": "NKM",
    "富士山静岡": "FSZ", "静岡": "FSZ", "富山": "TOY", "小松": "KMQ",
    "能登": "NTQ", "福井": "FKJ",
    # 近畿
    "伊丹": "ITM", "大阪（伊丹）": "ITM", "関西": "KIX", "大阪（関西）": "KIX",
    "神戸": "UKB", "南紀白浜": "SHM", "但馬": "TJH", "コウノトリ但馬": "TJH",
    # 中国・四国
    "鳥取": "TTJ", "米子": "YGJ", "出雲": "IZO", "石見": "IWJ", "萩・石見": "IWJ",
    "隠岐": "OKI", "岡山": "OKJ", "広島": "HIJ", "岩国": "IWK",
    "山口宇部": "UBJ", "徳島": "TKS", "高松": "TAK", "松山": "MYJ", "高知": "KCZ",
    # 九州・沖縄
    "福岡": "FUK", "北九州": "KKJ", "佐賀": "HSG", "長崎": "NGS",
    "壱岐": "IKI", "対馬": "TSJ", "五島福江": "FUJ", "福江": "FUJ",
    "熊本": "KMJ", "天草": "AXJ", "大分": "OIT", "宮崎": "KMI", "鹿児島": "KOJ",
    "奄美": "ASJ", "屋久島": "KUM", "種子島": "TGM", "喜界": "KKX",
    "徳之島": "TKN", "沖永良部": "OKE", "与論": "RNJ",
    "那覇": "OKA", "沖縄（那覇）": "OKA", "宮古": "MMY", "下地島": "SHI",
    "新石垣": "ISG", "石垣": "ISG", "久米島": "UEO", "与那国": "OGN",
    "多良間": "TRA", "南大東": "MMD", "北大東": "KTD",
    # 主要海外空港
    "ソウル（仁川）": "ICN", "ソウル（金浦）": "GMP", "釜山": "PUS", "台北（桃園）": "TPE",
    "台北（松山）": "TSA", "高雄": "KHH", "香港": "HKG", "シンガポール": "SIN",
    "バンコク（スワンナプーム）": "BKK", "バンコク（ドンムアン）": "DMK",
    "ホノルル": "HNL", "ロサンゼルス": "LAX", "サンフランシスコ": "SFO",
    "ニューヨーク": "JFK", "ロンドン": "LHR", "パリ": "CDG", "フランクフルト": "FRA",
}

# 空港名エイリアス（天気APIの座標検索で表記揺れを吸収）
AIRPORT_ALIASES = {
    "福江": "五島福江",
    "東京（羽田）": "羽田",
    "東京（成田）": "成田",
    "名古屋（中部）": "中部",
    "名古屋（小牧）": "小牧",
    "静岡": "富士山静岡",
    "大阪（伊丹）": "伊丹",
    "大阪（関西）": "関西",
    "コウノトリ但馬": "但馬",
    "萩・石見": "石見",
    "沖縄（那覇）": "那覇",
    "石垣": "新石垣",
    "丘珠": "札幌丘珠",
}

# 日本全国の主要・地方空港マッピングおよび海外就航地
AIRPORT_COORDS = {
    # 北海道
    "新千歳": {"lat": 42.7752, "lon": 141.6923},
    "函館": {"lat": 41.7700, "lon": 140.8219},
    "旭川": {"lat": 43.6708, "lon": 142.4475},
    "釧路": {"lat": 43.0411, "lon": 144.1931},
    "帯広": {"lat": 42.7333, "lon": 143.2172},
    "女満別": {"lat": 43.8806, "lon": 144.1642},
    "稚内": {"lat": 45.4039, "lon": 141.8006},
    "中標津": {"lat": 43.5775, "lon": 144.9603},
    "紋別": {"lat": 44.3042, "lon": 143.4042},
    "奥尻": {"lat": 42.0719, "lon": 139.4328},
    "利尻": {"lat": 45.2422, "lon": 141.1858},
    "札幌丘珠": {"lat": 43.1161, "lon": 141.3800},
    # 東北
    "青森": {"lat": 40.7347, "lon": 140.6906},
    "三沢": {"lat": 40.7033, "lon": 141.3683},
    "花巻": {"lat": 39.4308, "lon": 141.1356},
    "仙台": {"lat": 38.1397, "lon": 140.9169},
    "秋田": {"lat": 39.6156, "lon": 140.2186},
    "大館能代": {"lat": 40.1919, "lon": 140.3708},
    "山形": {"lat": 38.4119, "lon": 140.3711},
    "庄内": {"lat": 38.8122, "lon": 139.7878},
    "福島": {"lat": 37.2272, "lon": 140.4319},
    # 関東・甲信越
    "羽田": {"lat": 35.5494, "lon": 139.7798},
    "成田": {"lat": 35.7647, "lon": 140.3863},
    "茨城": {"lat": 36.1808, "lon": 140.4144},
    "大島": {"lat": 34.7822, "lon": 139.3603},
    "八丈島": {"lat": 33.1147, "lon": 139.7858},
    "三宅島": {"lat": 34.0736, "lon": 139.5603},
    "調布": {"lat": 35.6717, "lon": 139.5281},
    "新潟": {"lat": 37.9558, "lon": 139.1214},
    "松本": {"lat": 36.1667, "lon": 137.9228},
    # 中部・北陸
    "中部": {"lat": 34.8583, "lon": 136.8053},
    "小牧": {"lat": 35.2550, "lon": 136.9244},
    "富士山静岡": {"lat": 34.7961, "lon": 138.1894},
    "富山": {"lat": 36.6483, "lon": 137.1875},
    "小松": {"lat": 36.3947, "lon": 136.4075},
    "能登": {"lat": 37.2931, "lon": 136.9603},
    "福井": {"lat": 36.1417, "lon": 136.2242},
    # 近畿
    "伊丹": {"lat": 34.7855, "lon": 135.4382},
    "関西": {"lat": 34.4320, "lon": 135.2304},
    "神戸": {"lat": 34.6328, "lon": 135.2239},
    "南紀白浜": {"lat": 33.6622, "lon": 135.3622},
    "但馬": {"lat": 35.5136, "lon": 134.7869},
    # 中国・四国
    "鳥取": {"lat": 35.5300, "lon": 134.1664},
    "米子": {"lat": 35.4922, "lon": 133.2364},
    "出雲": {"lat": 35.4136, "lon": 132.8894},
    "石見": {"lat": 34.6764, "lon": 131.7900},
    "隠岐": {"lat": 36.1811, "lon": 133.3333},
    "岡山": {"lat": 34.7569, "lon": 133.8553},
    "広島": {"lat": 34.4361, "lon": 132.9194},
    "岩国": {"lat": 34.1439, "lon": 132.2361},
    "山口宇部": {"lat": 33.9300, "lon": 131.2489},
    "徳島": {"lat": 34.1328, "lon": 134.6067},
    "高松": {"lat": 34.2142, "lon": 134.0156},
    "松山": {"lat": 33.8272, "lon": 132.7000},
    "高知": {"lat": 33.5461, "lon": 133.6694},
    # 九州・沖縄
    "福岡": {"lat": 33.5859, "lon": 130.4507},
    "北九州": {"lat": 33.8456, "lon": 131.0347},
    "佐賀": {"lat": 33.1497, "lon": 130.3022},
    "長崎": {"lat": 32.9169, "lon": 129.9136},
    "壱岐": {"lat": 33.7489, "lon": 129.7850},
    "対馬": {"lat": 34.2881, "lon": 129.3308},
    "五島福江": {"lat": 32.6664, "lon": 128.8328},
    "熊本": {"lat": 32.8372, "lon": 130.8553},
    "天草": {"lat": 32.4819, "lon": 130.1586},
    "大分": {"lat": 33.4794, "lon": 131.7372},
    "宮崎": {"lat": 31.8772, "lon": 131.4486},
    "鹿児島": {"lat": 31.8033, "lon": 130.7194},
    "奄美": {"lat": 28.4306, "lon": 129.7125},
    "屋久島": {"lat": 30.3853, "lon": 130.6592},
    "種子島": {"lat": 30.6094, "lon": 130.9583},
    "喜界": {"lat": 28.3211, "lon": 129.9281},
    "徳之島": {"lat": 27.8364, "lon": 128.8814},
    "沖永良部": {"lat": 27.4256, "lon": 128.7008},
    "与論": {"lat": 27.0439, "lon": 128.4011},
    "那覇": {"lat": 26.1958, "lon": 127.6458},
    "宮古": {"lat": 24.7828, "lon": 125.2950},
    "下地島": {"lat": 24.8267, "lon": 125.1447},
    "新石垣": {"lat": 24.3964, "lon": 124.2450},
    "久米島": {"lat": 26.3636, "lon": 126.7136},
    "与那国": {"lat": 24.4672, "lon": 122.9772},
    "多良間": {"lat": 24.6539, "lon": 124.6775},
    "南大東": {"lat": 25.8467, "lon": 131.2636},
    "北大東": {"lat": 25.9464, "lon": 131.3286},
    "慶良間": {"lat": 26.1683, "lon": 127.2931},
    "粟国": {"lat": 26.5928, "lon": 127.2386},
    # 海外
    "ソウル（仁川）": {"lat": 37.4692, "lon": 126.4505},
    "ソウル（金浦）": {"lat": 37.5587, "lon": 126.7906},
    "釜山": {"lat": 35.1795, "lon": 128.9382},
    "大邱": {"lat": 35.5644, "lon": 128.6617},
    "済州": {"lat": 33.5113, "lon": 126.4930},
    "清州": {"lat": 36.7166, "lon": 127.4994},
    "北京（首都）": {"lat": 40.0799, "lon": 116.6031},
    "北京（大興）": {"lat": 39.5097, "lon": 116.4106},
    "上海": {"lat": 31.1443, "lon": 121.8083},
    "広州": {"lat": 23.3924, "lon": 113.2988},
    "深圳": {"lat": 22.6393, "lon": 113.8107},
    "成都": {"lat": 30.5785, "lon": 103.9471},
    "大連": {"lat": 38.9656, "lon": 121.5386},
    "青島": {"lat": 36.2660, "lon": 120.3740},
    "天津": {"lat": 39.1244, "lon": 117.3461},
    "杭州": {"lat": 30.2295, "lon": 120.4344},
    "西安": {"lat": 34.4471, "lon": 108.7514},
    "南京": {"lat": 31.7420, "lon": 118.8620},
    "石家庄": {"lat": 38.2797, "lon": 114.6953},
    "福州": {"lat": 25.9353, "lon": 119.6631},
    "香港": {"lat": 22.3080, "lon": 113.9185},
    "マカオ": {"lat": 22.1494, "lon": 113.5914},
    "台北（桃園）": {"lat": 25.0797, "lon": 121.2342},
    "台北（松山）": {"lat": 25.0680, "lon": 121.5519},
    "高雄": {"lat": 22.5771, "lon": 120.3500},
    "台中": {"lat": 24.2575, "lon": 120.6200},
    "台南": {"lat": 22.9514, "lon": 120.2086},
    "シンガポール": {"lat": 1.3644, "lon": 103.9915},
    "バンコク（スワンナプーム）": {"lat": 13.6900, "lon": 100.7501},
    "バンコク（ドンムアン）": {"lat": 13.9126, "lon": 100.6067},
    "チェンマイ": {"lat": 18.7668, "lon": 98.9626},
    "プーケット": {"lat": 8.1132, "lon": 98.3169},
    "ハノイ": {"lat": 21.2212, "lon": 105.8072},
    "ホーチミン": {"lat": 10.8185, "lon": 106.6520},
    "ダナン": {"lat": 16.0439, "lon": 108.1994},
    "ニャチャン": {"lat": 12.1994, "lon": 109.2158},
    "マニラ": {"lat": 14.5086, "lon": 121.0194},
    "セブ": {"lat": 10.3508, "lon": 123.9788},
    "クラーク": {"lat": 15.1858, "lon": 120.5597},
    "クアラルンプール": {"lat": 2.7456, "lon": 101.7099},
    "コタキナバル": {"lat": 5.9372, "lon": 116.0511},
    "ブルネイ": {"lat": 4.9444, "lon": 114.9283},
    "ジャカルタ": {"lat": -6.1256, "lon": 106.6558},
    "デンパサール": {"lat": -8.7482, "lon": 115.1672},
    "デリー": {"lat": 28.5562, "lon": 77.1000},
    "ムンバイ": {"lat": 19.0887, "lon": 72.8679},
    "ベンガルール": {"lat": 13.1986, "lon": 77.7066},
    "コロンボ": {"lat": 7.1808, "lon": 79.8842},
    "ドバイ": {"lat": 25.2532, "lon": 55.3657},
    "アブダビ": {"lat": 24.4330, "lon": 54.6511},
    "ドーハ": {"lat": 25.2731, "lon": 51.6081},
    "リヤド": {"lat": 24.9576, "lon": 46.6988},
    "イスタンブール": {"lat": 41.2753, "lon": 28.7519},
    "アディスアベバ": {"lat": 8.9779, "lon": 38.7993},
    "カイロ": {"lat": 30.1219, "lon": 31.4056},
    "パリ": {"lat": 49.0097, "lon": 2.5479},
    "フランクフルト": {"lat": 50.0333, "lon": 8.5706},
    "ミュンヘン": {"lat": 48.3538, "lon": 11.7861},
    "アムステルダム": {"lat": 52.3105, "lon": 4.7683},
    "ヘルシンキ": {"lat": 60.3172, "lon": 24.9633},
    "ロンドン": {"lat": 51.4700, "lon": -0.4543},
    "チューリッヒ": {"lat": 47.4647, "lon": 8.5492},
    "ウィーン": {"lat": 48.1103, "lon": 16.5697},
    "ローマ": {"lat": 41.8003, "lon": 12.2389},
    "ミラノ": {"lat": 45.6306, "lon": 8.7281},
    "マドリード": {"lat": 40.4936, "lon": -3.5668},
    "ワルシャワ": {"lat": 52.1657, "lon": 20.9671},
    "ストックホルム": {"lat": 59.6519, "lon": 17.9186},
    "ロサンゼルス": {"lat": 33.9416, "lon": -118.4085},
    "サンフランシスコ": {"lat": 37.6213, "lon": -122.3790},
    "シカゴ": {"lat": 41.9742, "lon": -87.9073},
    "ヒューストン": {"lat": 29.9844, "lon": -95.3414},
    "ニューヨーク": {"lat": 40.6413, "lon": -73.7781},
    "シアトル": {"lat": 47.4502, "lon": -122.3088},
    "アトランタ": {"lat": 33.6407, "lon": -84.4277},
    "ダラス": {"lat": 32.8998, "lon": -97.0403},
    "ホノルル": {"lat": 21.3187, "lon": -157.9225},
    "コナ": {"lat": 19.7388, "lon": -156.0456},
    "グアム": {"lat": 13.4834, "lon": 144.7960},
    "サイパン": {"lat": 15.1189, "lon": 145.7292},
    "バンクーバー": {"lat": 49.1967, "lon": -123.1815},
    "トロント": {"lat": 43.6777, "lon": -79.6248},
    "メキシコシティ": {"lat": 19.4363, "lon": -99.0721},
    "シドニー": {"lat": -33.9461, "lon": 151.1772},
    "メルボルン": {"lat": -37.6690, "lon": 144.8410},
    "ブリスベン": {"lat": -27.3842, "lon": 153.1175},
    "ケアンズ": {"lat": -16.8858, "lon": 145.7556},
    "ゴールドコースト": {"lat": -28.1644, "lon": 153.5042},
    "パース": {"lat": -31.9403, "lon": 115.9669},
    "オークランド": {"lat": -37.0082, "lon": 174.7850},
    "パペーテ": {"lat": -17.5556, "lon": -149.6111},
    "ヌーメア": {"lat": -22.2597, "lon": 166.4714},
    "ナンディ": {"lat": -17.7526, "lon": 177.4452},
    "ウランバートル": {"lat": 47.8431, "lon": 106.9650}
}

WEATHER_ICONS = {
    0: "☀️", 1: "🌤️", 2: "⛅", 3: "☁️",
    45: "🌫️", 48: "🌫️",
    51: "🌧️", 53: "🌧️", 55: "🌧️",
    61: "☔", 63: "☔", 65: "☔",
    71: "❄️", 73: "❄️", 75: "❄️",
    80: "🌦️", 81: "🌦️", 82: "🌦️",
    95: "⚡", 96: "⚡", 99: "⚡"
}

ALLOWED_FLIGHT_KEYS = {
    "gate", "title_ja", "title_en", "destination_ja", "destination_en",
    "airline_code", "flight_no", "co_airline_code", "co_flight_no",
    "departure_time", "changed_time", "boarding_time",
    "weather_icon", "weather_temp", "weather_temp_min", "weather_date",
    "notice_message"
}

flight_data = {
    "gate": "82",
    "title_ja": "搭乗中",
    "title_en": "NOW BOARDING",
    "destination_ja": "五島福江",
    "destination_en": "GOTO FUKUE",
    "airline_code": "ORC",
    "flight_no": "ORC97",
    "co_airline_code": "ANA",
    "co_flight_no": "ANA4697",
    "departure_time": "9:35",
    "changed_time": "9:45",
    "boarding_time": "9:15",
    "weather_icon": "☀️",
    "weather_temp": "21°C",
    "weather_temp_min": "12°C",
    "weather_date": datetime.now(JST).strftime("%m月%d日"),
    "notice_message": "おくれ（使用機到着遅れのため）"
}

def _to_epoch_seconds(ts):
    if not ts:
        return None
    try:
        val = float(ts)
    except (TypeError, ValueError):
        return None
    return val / 1000.0 if val > 1e12 else val

def _normalize_gate(gate):
    g = (gate or "").strip().upper()
    if not g:
        return ""
    m = re.fullmatch(r"0*(\d+)([A-Z]?)", g)
    if m:
        return f"{int(m.group(1))}{m.group(2)}"
    return g

def format_unix_time(ts):
    epoch = _to_epoch_seconds(ts)
    if not epoch:
        return ""
    dt = datetime.fromtimestamp(epoch, tz=JST)
    if sys.platform == "win32":
        return dt.strftime("%#H:%M")
    return dt.strftime("%-H:%M")

def pick_best_flight(flights, target_gate="", max_future_sec=4 * 3600, max_past_sec=1800):
    if not flights:
        return None

    now_ts = datetime.now(timezone.utc).timestamp()
    target_gate_norm = _normalize_gate(target_gate)

    def in_window(f):
        t = _to_epoch_seconds(f.get("scheduleTime"))
        if t is None:
            return False
        return (now_ts - max_past_sec) <= t <= (now_ts + max_future_sec)

    active_flights = [
        f for f in flights
        if (f.get("status") or "").upper() not in {"DEPARTED", "ARRIVED", "CANCELED", "CANCELLED"}
        and in_window(f)
    ]
    if not active_flights:
        return None

    # ゲート指定がある場合は一致する便のみを対象とし、別ゲートへフォールバックしない
    if target_gate_norm:
        gate_matches = [
            f for f in active_flights
            if _normalize_gate(f.get("gate")) == target_gate_norm
        ]
        if not gate_matches:
            return None
        return min(
            gate_matches,
            key=lambda f: abs(_to_epoch_seconds(f["scheduleTime"]) - now_ts)
        )

    return min(
        active_flights,
        key=lambda f: abs(_to_epoch_seconds(f["scheduleTime"]) - now_ts)
    )

@app.route('/')
def index():
    return render_template('main.html')

@app.route('/api/flight-data', methods=['GET'])
def get_flight_data():
    data = dict(flight_data)
    data["weather_date"] = datetime.now(JST).strftime("%m月%d日")
    return jsonify(data)

@app.route('/api/update-flight-data', methods=['POST'])
def update_flight_data():
    req_data = request.get_json(silent=True)
    if isinstance(req_data, dict):
        for k, v in req_data.items():
            if k in ALLOWED_FLIGHT_KEYS:
                flight_data[k] = v
    return jsonify(flight_data)

@app.route('/api/weather', methods=['GET'])
def get_weather():
    dest = (request.args.get('destination') or '五島福江').strip()
    dest = AIRPORT_ALIASES.get(dest, dest)
    coords = AIRPORT_COORDS.get(dest, AIRPORT_COORDS["福岡"])

    try:
        url = (
            f"https://api.open-meteo.com/v1/forecast"
            f"?latitude={coords['lat']}&longitude={coords['lon']}"
            f"&current_weather=true&daily=temperature_2m_min&timezone=auto"
        )
        response = requests.get(url, timeout=5)
        response.raise_for_status()
        data = response.json()

        if "current_weather" in data:
            current = data["current_weather"]
            temp = f"{round(current['temperature'])}°C"
            weather_code = current.get("weathercode", 0)
            icon = WEATHER_ICONS.get(weather_code, "☀️")
            temp_min = "--°C"
            daily_min = (data.get("daily") or {}).get("temperature_2m_min") or []
            if daily_min:
                temp_min = f"{round(daily_min[0])}°C"
            return jsonify({"icon": icon, "temp": temp, "temp_min": temp_min})
    except Exception as e:
        print("天気API取得エラー:", e, file=sys.stderr, flush=True)

    return jsonify({"icon": "☀️", "temp": "--°C", "temp_min": "--°C"})

@app.route('/api/fetch-live-flight', methods=['POST'])
def fetch_live_flight():
    req = request.get_json(silent=True) or {}
    airport_input = (req.get("airport") or "羽田").strip()
    gate = (req.get("gate") or "").strip()
    iata = AIRPORT_TO_IATA.get(airport_input, airport_input.upper())

    base_dir = Path(__file__).resolve().parent
    candidates = [
        base_dir / "python_scripts" / "fetch_flights.py",
        base_dir / "fetch_flights.py",
    ]
    script_path = next((p for p in candidates if p.exists()), None)
    if not script_path:
        return jsonify({
            "status": "error",
            "message": "fetch_flights.py が見つかりません",
        }), 500

    try:
        proc = subprocess.run(
            [sys.executable, str(script_path), iata, "departures"],
            capture_output=True,
            text=True,
            timeout=20,
        )
    except subprocess.TimeoutExpired:
        return jsonify({"status": "error", "message": "フライト情報の取得がタイムアウトしました"}), 504
    except Exception as e:
        print("fetch_flights.py 実行エラー:", e, file=sys.stderr, flush=True)
        return jsonify({"status": "error", "message": "取得処理の実行に失敗しました"}), 500

    if proc.returncode != 0:
        if proc.stderr:
            print("fetch_flights.py stderr:", proc.stderr, file=sys.stderr, flush=True)
        return jsonify({"status": "error", "message": "フライト情報の取得に失敗しました"}), 500

    try:
        flights = json.loads(proc.stdout or "[]")
    except json.JSONDecodeError:
        return jsonify({"status": "error", "message": "取得データの解析に失敗しました"}), 500

    epoch_times = sorted(
        t for t in (_to_epoch_seconds(f.get("scheduleTime")) for f in flights) if t is not None
    )
    range_jst = (
        f"{format_unix_time(epoch_times[0])}..{format_unix_time(epoch_times[-1])}"
        if epoch_times else "-"
    )

    picked = pick_best_flight(flights, gate)
    if not picked:
        print(
            f"[fetch-live-flight] iata={iata} gate_req={gate} count={len(flights)} range={range_jst} picked=NONE",
            flush=True,
        )
        msg = (
            f"ゲート {gate} に一致する便が見つかりませんでした"
            if gate else "現在時刻付近の該当便が見つかりませんでした"
        )
        return jsonify({"status": "error", "message": msg}), 404

    sched_ts = picked.get("scheduleTime")
    est_ts = picked.get("estimatedTime")
    cs_num = picked.get("codeshareNumber") or ""
    cs_airline = "".join(ch for ch in cs_num[:3] if ch.isalpha())

    print(
        f"[fetch-live-flight] iata={iata} gate_req={gate} count={len(flights)} range={range_jst} "
        f"picked={picked.get('flightNumber')} gate={picked.get('gate')} "
        f"status={picked.get('status')} sched_jst={format_unix_time(sched_ts)}",
        flush=True,
    )

    raw_status = (picked.get("status") or "ON TIME").upper()
    if "BOARD" in raw_status:
        title_ja, title_en = "搭乗中", "NOW BOARDING"
    elif "DELAY" in raw_status:
        title_ja, title_en = "出発遅延", "DELAYED"
    elif "CANCEL" in raw_status:
        title_ja, title_en = "欠航", "CANCELLED"
    else:
        title_ja, title_en = "搭乗ご案内", "BOARDING"

    flight_data.update({
        "gate": picked.get("gate") or gate,
        "title_ja": title_ja,
        "title_en": title_en,
        "destination_ja": picked.get("destination") or flight_data["destination_ja"],
        "destination_en": picked.get("destinationSub") or flight_data["destination_en"],
        "airline_code": (picked.get("airline") or {}).get("code") or "",
        "flight_no": picked.get("flightNumber") or "",
        "co_airline_code": cs_airline,
        "co_flight_no": cs_num,
        "departure_time": format_unix_time(sched_ts),
        "changed_time": format_unix_time(est_ts) if est_ts else "",
    })

    return jsonify({
        "status": "ok",
        "matched_gate": picked.get("gate", ""),
        "data": flight_data,
    })

@app.route('/api/health', methods=['GET'])
def health():
    return jsonify({"ok": True}), 200

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=False)
