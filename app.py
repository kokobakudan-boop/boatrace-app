import base64
import json
import re
import pandas as pd
import streamlit as st
import urllib.error
import urllib.request
from logic import (
    calc_scores,
    judge_race_type,
    parse_ex_st_value,
    parse_flying_count,
    parse_series_avg,
    suggest_formations,
    suggest_scenario,
)
from motor_master import (
    extract_text_from_pdf,
    infer_motor_rank,
    load_motors_csv,
    parse_chokuzen_text,
    parse_entry_lines,
    parse_motor_lines,
)

st.set_page_config(
    page_title="艇メモ | 競艇日和×テレボート風 予想ノート",
    page_icon="🚤",
    layout="wide",
)

WAKU_COLORS = {
    1: "#FFFFFF",
    2: "#1E293B",
    3: "#E11D48",
    4: "#2563EB",
    5: "#FACC15",
    6: "#16A34A",
}

VENUES_24 = [
    "桐生", "戸田", "江戸川", "平和島", "多摩川", "浜名湖",
    "蒲郡", "常滑", "津", "三国", "びわこ", "住之江",
    "尼崎", "鳴門", "丸亀", "児島", "宮島", "徳山",
    "下関", "若松", "芦屋", "福岡", "唐津", "大村",
]

VENUE_HIRAGANA_MAP = {
    "きりゅう": "桐生",
    "とだ": "戸田",
    "えどがわ": "江戸川",
    "へいわじま": "平和島",
    "たまがわ": "多摩川",
    "はまなこ": "浜名湖",
    "がまごおり": "蒲郡",
    "とこなめ": "常滑",
    "つ": "津",
    "みくに": "三国",
    "びわこ": "びわこ",
    "すみのえ": "住之江",
    "あまがさき": "尼崎",
    "なると": "鳴門",
    "まるがめ": "丸亀",
    "こじま": "児島",
    "みやじま": "宮島",
    "とくやま": "徳山",
    "しものせき": "下関",
    "わかまつ": "若松",
    "あしや": "芦屋",
    "ふくおか": "福岡",
    "からつ": "唐津",
    "おおむら": "大村",
}

WIND_DIRS = ["なし", "向かい", "追い", "左横", "右横"]
RANKS = ["上位", "中堅", "下位"]
STYLES = ["逃げ", "差し", "まくり差し", "まくり"]
GEMINI_MODEL = "gemini-3.8-flash"

DEFAULTS = [
    (1, "海老澤泰行", 31, "逃げ", 6.79, 0.0, 54.4, 6.77, "1-1-1-1-3-1-4-1", "3952/A1", "F0/L0", 0.14, "F.01", 1),
    (2, "櫻井優", 73, "差し", 6.90, 0.0, 53.1, 4.79, "3-1-3-1-2-6-1", "4731/B1", "F0/L0", 0.16, ".09", 2),
    (3, "後藤翔之", 36, "まくり差し", 6.87, 0.0, 54.5, 6.16, "2-3-1-4-3-4-1", "5368/B1", "F1/L0", 0.17, ".01", 3),
    (4, "向後龍一", 64, "まくり", 6.76, -0.5, 52.0, 6.06, "1-3-4-1-2-5-3-2", "3641/A1", "F0/L0", 0.17, ".14", 4),
    (5, "田代達也", 50, "まくり", 6.88, 0.5, 52.4, 5.87, "4-4-1-1-1-3-2", "5226/B1", "F0/L0", 0.16, "F.02", 5),
    (6, "塚越海斗", 51, "差し", 6.86, 0.0, 53.3, 6.37, "3-2-3-2-2-2-2-2", "4857/A1", "F1/L0", 0.16, "F.09", 6),
]

st.markdown(
    """
    <style>
    .stApp { background: linear-gradient(180deg, #E0F2FE 0%, #F1F5F9 260px, #F8FAFC 100%); }
    .kb-hero { background: linear-gradient(125deg, #082F49 0%, #0C4A6E 45%, #0284C7 100%); color: #fff; padding: 18px 22px; border-radius: 16px; margin-bottom: 14px; }
    .kb-hero-title { font-size: 25px; font-weight: 900; margin: 0; }
    .kb-hero-desc { margin: 4px 0 0 0; font-size: 13px; color: #BAE6FD; }
    .kb-honmei { background: linear-gradient(90deg, #ECFDF5 0%, #E0F2FE 100%); border: 1px solid #7DD3FC; border-left: 7px solid #0284C7; border-radius: 12px; padding: 12px 16px; margin-bottom: 12px; }
    .kb-ana { background: linear-gradient(90deg, #FFF1F2 0%, #FEF3C7 100%); border: 1px solid #FDA4AF; border-left: 7px solid #E11D48; border-radius: 12px; padding: 12px 16px; margin-bottom: 12px; }
    .kb-badge { display: inline-block; padding: 3px 10px; border-radius: 999px; font-size: 12px; font-weight: 800; margin-right: 8px; }
    .kb-b-honmei { background: #0284C7; color: #fff; }
    .kb-b-ana { background: #E11D48; color: #fff; }
    .kb-compact-card { background: #fff; border: 1px solid #CBD5E1; border-radius: 10px; padding: 9px 12px; margin-bottom: 7px; display: flex; justify-content: space-between; align-items: center; gap: 8px; }
    .kb-waku { display: inline-flex; align-items: center; justify-content: center; width: 30px; height: 30px; border-radius: 8px; font-weight: 900; font-size: 14px; border: 1.5px solid #94A3B8; margin-right: 10px; flex-shrink: 0; }
    .kb-chip { display: inline-block; background: #F1F5F9; color: #334155; border-radius: 6px; padding: 2px 7px; font-size: 11px; font-weight: 600; margin-right: 4px; margin-top: 3px; }
    .kb-chip-motor { display: inline-block; background: #EFF6FF; color: #1D4ED8; border: 1px solid #BFDBFE; border-radius: 6px; padding: 2px 7px; font-size: 11px; font-weight: 700; margin-right: 4px; margin-top: 3px; }
    .kb-chip-zk { display: inline-block; background: #ECFDF5; color: #047857; border: 1px solid #A7F3D0; border-radius: 6px; padding: 2px 7px; font-size: 11px; font-weight: 700; margin-right: 4px; margin-top: 3px; }
    .kb-memo-player { display: inline-block; background: #FEF9C3; color: #854D0E; border: 1px solid #FDE047; border-radius: 6px; padding: 1px 7px; font-size: 11px; font-weight: 700; margin-right: 4px; margin-top: 3px; }
    .kb-memo-motor { display: inline-block; background: #E0E7FF; color: #3730A3; border: 1px solid #A5B4FC; border-radius: 6px; padding: 1px 7px; font-size: 11px; font-weight: 700; margin-right: 4px; margin-top: 3px; }
    .kb-f-alert { display: inline-block; background: #FEE2E2; color: #B91C1C; border-radius: 5px; padding: 1px 6px; font-size: 10px; font-weight: 800; margin-left: 5px; }
    .kb-score-val { font-size: 20px; font-weight: 900; color: #0C4A6E; text-align: right; line-height: 1.1; }
    .tb-sheet { background: #fff; border: 2px solid #0C4A6E; border-radius: 14px; overflow: hidden; margin-bottom: 12px; }
    .tb-sheet-head { background: linear-gradient(90deg, #0C4A6E 0%, #0284C7 100%); color: #fff; padding: 9px 14px; font-size: 13px; font-weight: 800; display: flex; justify-content: space-between; }
    .tb-grid { display: grid; grid-template-columns: 54px repeat(6, 1fr); border-top: 1px solid #CBD5E1; align-items: center; text-align: center; }
    .tb-row-label { background: #F1F5F9; font-size: 12px; font-weight: 800; padding: 9px 4px; border-right: 1px solid #CBD5E1; }
    .tb-cell { padding: 6px 3px; border-right: 1px solid #E2E8F0; }
    .tb-ball { display: inline-flex; align-items: center; justify-content: center; width: 32px; height: 32px; border-radius: 50%; font-size: 14px; font-weight: 900; border: 2px solid #CBD5E1; color: #94A3B8; background: #F8FAFC; }
    .tb-ball-on { border-color: #0F172A; transform: scale(1.05); }
    .tb-points-bar { background: #F0F9FF; border-top: 1px solid #BAE6FD; padding: 9px 14px; display: flex; justify-content: space-between; font-size: 13px; font-weight: 800; color: #0C4A6E; }
    .st-board { background: repeating-linear-gradient(180deg, #8CD3F5 0px, #A6E1FA 18px, #7BC8EE 36px); border: 2px solid #1D4ED8; border-radius: 10px; overflow: hidden; margin-bottom: 12px; }
    .st-head { background: #1D4ED8; color: #fff; font-weight: 800; text-align: center; padding: 6px; font-size: 13px; }
    .st-row { display: grid; grid-template-columns: 44px 1fr 74px; align-items: center; border-top: 1px solid rgba(29, 78, 216, 0.22); padding: 6px 8px; }
    .st-waku { width: 32px; height: 32px; display: flex; align-items: center; justify-content: center; font-weight: 900; border: 1.5px solid #334155; }
    .st-lane { position: relative; height: 34px; display: flex; align-items: center; overflow: hidden; }
    .st-line { position: absolute; left: 84%; top: 0; bottom: 0; width: 3px; background: #FACC15; box-shadow: 0 0 0 1px rgba(180, 83, 9, 0.35); z-index: 1; }
    .st-boat { position: relative; z-index: 2; padding: 3px 9px; border-radius: 6px; font-size: 12px; font-weight: 900; border: 1.5px solid #0F172A; box-shadow: 0 2px 4px rgba(0, 0, 0, 0.2); white-space: nowrap; }
    .st-val { text-align: right; font-weight: 900; font-size: 13px; padding-left: 6px; }
    .st-f { color: #DC2626; }
    .wx-card { border: 2px solid #1E40AF; border-radius: 6px; overflow: hidden; background: linear-gradient(180deg, #7DD3FC 0%, #BAE6FD 72%, #E0F2FE 100%); margin-bottom: 12px; }
    .wx-head { background: #1E40AF; color: #fff; font-weight: 800; font-size: 13px; text-align: center; padding: 6px 10px; }
    .wx-body { padding: 12px 12px 10px 12px; }
    .wx-top-row { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; margin-bottom: 10px; }
    .wx-box { background: #FFFFFF; border: 1px solid #94A3B8; border-radius: 4px; padding: 5px 8px; text-align: center; font-size: 12px; font-weight: 800; color: #0F172A; }
    .wx-wind-wrap { display: flex; flex-direction: column; align-items: center; justify-content: center; margin: 6px 0 10px 0; }
    .wx-wind-box { background: #FFFFFF; border: 1.5px solid #64748B; border-radius: 4px; padding: 5px 14px; font-size: 13px; font-weight: 900; color: #0F172A; }
    .wx-arrow { font-size: 32px; line-height: 1; color: #EA580C; margin-top: 4px; font-weight: 900; }
    .wx-marks { display: flex; justify-content: space-between; align-items: center; font-size: 12px; font-weight: 800; color: #DC2626; border-bottom: 1.5px solid #94A3B8; padding-bottom: 2px; margin-bottom: 10px; }
    .wx-stand { background: #E2E8F0; border-top: 1px solid #94A3B8; text-align: center; padding: 6px; font-size: 12px; font-weight: 800; color: #334155; }
    </style>
    """,
    unsafe_allow_html=True,
)


def norm_player_key(name: str) -> str:
    return str(name).replace(" ", "").replace("\u3000", "").strip()


def normalize_venue_name(raw_name: str) -> str | None:
    if not raw_name:
        return None
    s = str(raw_name).replace("BOATRACE", "").replace("ボートレース", "").strip()
    if s in VENUES_24:
        return s
    if s in VENUE_HIRAGANA_MAP:
        return VENUE_HIRAGANA_MAP[s]
    for v in VENUES_24:
        if v in s:
            return v
    for hira, v in VENUE_HIRAGANA_MAP.items():
        if hira in s:
            return v
    return None


def rank_from_rate2(rate2: float | None) -> str:
    if rate2 is None:
        return "中堅"
    if rate2 >= 40.0:
        return "上位"
    if rate2 < 30.0:
        return "下位"
    return "中堅"


def get_gemini_api_key() -> str:
    try:
        key = st.secrets.get("GEMINI_API_KEY", "")
        if key:
            return str(key).strip()
    except Exception:
        pass
    return str(st.session_state.get("runtime_gemini_api_key", "")).strip()


def call_gemini_vision(images: list[tuple[bytes, str]], prompt_text: str, api_key: str) -> dict:
    parts = [{"text": prompt_text}]
    for raw_bytes, mime_type in images:
        parts.append({
            "inline_data": {
                "mime_type": mime_type or "image/png",
                "data": base64.b64encode(raw_bytes).decode("ascii"),
            }
        })

    payload = {
        "contents": [{"parts": parts}],
        "generationConfig": {
            "temperature": 0.1,
            "responseMimeType": "application/json",
        },
    }
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent?key={api_key}"
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=45) as resp:
            body = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Gemini API HTTP {e.code}: {detail[:300]}") from e

    candidates = body.get("candidates") or []
    if not candidates:
        raise RuntimeError("Gemini API から候補が返りませんでした。")
    text_out = "".join(
        p.get("text", "")
        for p in (candidates[0].get("content", {}).get("parts") or [])
    ).strip()
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", text_out, flags=re.IGNORECASE | re.DOTALL).strip()
    return json.loads(cleaned)


def extract_chokuzen_from_images(images: list[tuple[bytes, str]], api_key: str) -> dict:
    prompt = (
        "あなたは競艇（ボートレース）の直前情報スクショ読取アシスタントです。"
        "添付画像から読み取れる情報を厳密なJSONのみで返してください（Markdownコードブロック不要）。"
        "不明な項目はnullにしてください。\n"
        "スキーマ:\n"
        "{\n"
        '  "weather": {\n'
        '    "time_label": "10R時点" or null,\n'
        '    "wind_dir": "向かい" | "追い" | "左横" | "右横" | "なし" | null,\n'
        '    "wind_speed": number or null,\n'
        '    "air_temp": "2.0℃" or null,\n'
        '    "weather": "曇り" or null,\n'
        '    "water_temp": "7.0℃" or null,\n'
        '    "wave_height": "1cm" or null,\n'
        '    "arrow": "↑" or "↓" or "←" or "→" or null\n'
        "  },\n"
        '  "boats": [\n'
        '    {"waku": 1, "weight": 54.4, "ex_time": 6.79, "tilt": 0.0, "course": 1, "ex_st": "F.01"}\n'
        "  ]\n"
        "}\n"
        "スタート展示の並び順（上から1コース〜6コース）をcourseに反映し、"
        "フライング表示は 'F.01' のように先頭にFを付けてください。"
    )
    return call_gemini_vision(images, prompt, api_key)


def extract_motor_table_from_images(images: list[tuple[bytes, str]], api_key: str) -> dict:
    """公式HPの『モーター・ボート・前検タイム順位表』スクショを読み取る"""
    prompt = (
        "あなたは競艇（ボートレース）公式HPの『モーター・ボート・前検タイム』一覧表の読取アシスタントです。"
        "添付された1枚または複数枚のスクショから、表に載っている全行を漏れなく厳密なJSONのみで返してください。\n"
        "スキーマ:\n"
        "{\n"
        '  "venue": "丸亀" or null,\n'
        '  "rows": [\n'
        "    {\n"
        '      "rank_order": 1,\n'
        '      "reg_no": "4459",\n'
        '      "player": "片岡雅裕",\n'
        '      "player_class": "A2",\n'
        '      "motor_no": 38,\n'
        '      "motor_rate2": 54.3,\n'
        '      "boat_no": 36,\n'
        '      "boat_rate2": 30.2,\n'
        '      "zenken_time": 6.65\n'
        "    }\n"
        "  ]\n"
        "}\n"
        "注意:\n"
        "- 選手名の空白は詰めてください（例: '片岡 雅裕' -> '片岡雅裕'）。\n"
        "- motor_no, boat_no, rank_order は整数、motor_rate2, boat_rate2, zenken_time は数値で返してください。\n"
        "- 複数枚画像がある場合は重複行を除いて全行を結合してください。"
    )
    return call_gemini_vision(images, prompt, api_key)


def parse_ex_table_paste(text: str) -> list[dict]:
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    parsed = []
    for ln in lines:
        m = re.match(r"^([1-6])\s+(.+?)\s+(\d{2}\.\d)kg\s+(6\.\d{2}|7\.\d{2})\s+(-?\d(?:\.\d)?)", ln)
        if not m:
            continue
        parsed.append({
            "waku": int(m.group(1)),
            "player": norm_player_key(m.group(2)),
            "weight": float(m.group(3)),
            "ex_time": float(m.group(4)),
            "tilt": float(m.group(5)),
        })
    return parsed


def parse_start_ex_paste(text: str) -> list[dict]:
    results: list[dict] = []
    seen: set[int] = set()
    course_idx = 1

    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        m = re.match(r"^([1-6])\s+(F?\.?\d{1,2}|L\.?\d{1,2})$", line, re.IGNORECASE)
        if m:
            waku = int(m.group(1))
            if waku in seen:
                continue
            seen.add(waku)
            results.append({"waku": waku, "course": course_idx, "ex_st": m.group(2).upper()})
            course_idx += 1

    if results:
        return results

    tokens = [t.strip() for t in re.split(r"[\s\t\r\n]+", text) if t.strip()]
    i = 0
    while i < len(tokens) - 1 and course_idx <= 6:
        if re.fullmatch(r"[1-6]", tokens[i]) and re.fullmatch(r"(?:F|L)?\.\d{2}", tokens[i + 1], re.IGNORECASE):
            waku = int(tokens[i])
            if waku not in seen:
                seen.add(waku)
                results.append({"waku": waku, "course": course_idx, "ex_st": tokens[i + 1].upper()})
                course_idx += 1
            i += 2
            continue
        i += 1

    return results


def parse_weather_paste(text: str) -> dict:
    t = text.strip()
    out: dict = {}

    m_time = re.search(r"(\d{1,2}R時点)", t)
    if m_time:
        out["time_label"] = m_time.group(1)

    m_wind = re.search(r"風速\s*(\d+(?:\.\d+)?)\s*m", t, re.IGNORECASE)
    if m_wind:
        out["wind_speed"] = float(m_wind.group(1))

    m_temp = re.search(r"気温\s*(-?\d+(?:\.\d+)?)", t)
    if m_temp:
        out["air_temp"] = f"{float(m_temp.group(1)):.1f}℃"

    m_water = re.search(r"水温\s*(-?\d+(?:\.\d+)?)", t)
    if m_water:
        out["water_temp"] = f"{float(m_water.group(1)):.1f}℃"

    m_wave = re.search(r"波高\s*(\d+(?:\.\d+)?)\s*cm", t, re.IGNORECASE)
    if m_wave:
        out["wave_height"] = f"{m_wave.group(1)}cm"

    for cond in ["晴れ", "曇り", "雨", "雪", "霧"]:
        if cond in t:
            out["weather"] = cond
            break

    if "向かい" in t or "↓" in t or "↙" in t or "↘" in t:
        out["wind_dir"] = "向かい"
    elif "追い" in t or "↑" in t or "↗" in t or "↖" in t:
        out["wind_dir"] = "追い"
    elif "左横" in t or "←" in t:
        out["wind_
