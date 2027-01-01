import base64
from datetime import datetime, timedelta, timezone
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

VENUE_LINKS = {
    "桐生": {"code": "01", "top": "https://www.kiryu-kyotei.com/"},
    "戸田": {"code": "02", "top": "https://www.boatrace-toda.jp/"},
    "江戸川": {"code": "03", "top": "https://www.boatrace-edogawa.com/"},
    "平和島": {"code": "04", "top": "https://www.heiwajima.gr.jp/"},
    "多摩川": {"code": "05", "top": "https://www.boatrace-tamagawa.com/"},
    "浜名湖": {"code": "06", "top": "https://www.boatrace-hamanako.jp/"},
    "蒲郡": {"code": "07", "top": "https://www.gamagori-kyotei.com/"},
    "常滑": {"code": "08", "top": "https://www.boatrace-tokoname.jp/"},
    "津": {"code": "09", "top": "https://www.boatrace-tsu.com/"},
    "三国": {"code": "10", "top": "https://www.boatrace-mikuni.jp/"},
    "びわこ": {"code": "11", "top": "https://www.boatrace-biwako.jp/"},
    "住之江": {"code": "12", "top": "https://www.boatrace-suminoe.jp/"},
    "尼崎": {"code": "13", "top": "https://www.boatrace-amagasaki.jp/"},
    "鳴門": {"code": "14", "top": "https://www.n14.jp/"},
    "丸亀": {"code": "15", "top": "https://www.marugameboat.jp/"},
    "児島": {"code": "16", "top": "https://www.kojimaboat.jp/"},
    "宮島": {"code": "17", "top": "https://www.boatrace-miyajima.com/"},
    "徳山": {"code": "18", "top": "https://www.boatrace-tokuyama.jp/"},
    "下関": {"code": "19", "top": "https://www.boatrace-shimonoseki.jp/"},
    "若松": {"code": "20", "top": "https://www.wmb.jp/"},
    "芦屋": {"code": "21", "top": "https://www.boatrace-ashiya.com/"},
    "福岡": {"code": "22", "top": "https://www.boatrace-fukuoka.com/"},
    "唐津": {"code": "23", "top": "https://www.boatrace-karatsu.jp/"},
    "大村": {"code": "24", "top": "https://omurakyotei.jp/"},
}

VENUE_HIRAGANA_MAP = {
    "きりゅう": "桐生", "とだ": "戸田", "えどがわ": "江戸川", "へいわじま": "平和島",
    "たまがわ": "多摩川", "はまなこ": "浜名湖", "がまごおり": "蒲郡", "とこなめ": "常滑",
    "つ": "津", "みくに": "三国", "びわこ": "びわこ", "すみのえ": "住之江",
    "あまがさき": "尼崎", "なると": "鳴門", "まるがめ": "丸亀", "こじま": "児島",
    "みやじま": "宮島", "とくやま": "徳山", "しものせき": "下関", "わかまつ": "若松",
    "あしや": "芦屋", "ふくおか": "福岡", "からつ": "唐津", "おおむら": "大村",
}

WIND_DIRS = ["なし", "向かい", "追い", "左横", "右横"]
RANKS = ["上位", "中堅", "下位"]
STYLES = ["逃げ", "差し", "まくり差し", "まくり"]

GEMINI_MODELS = [
    "gemini-3.8-flash",
    "gemini-3.5-flash-lite",
    "gemini-3.1-flash-lite",
]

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
    .st-lane { position: relative; height: 34px; display: flex; align-items: center; overflow: visible; }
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
    .link-card { background: #fff; border: 1px solid #CBD5E1; border-radius: 10px; padding: 10px 12px; margin-bottom: 8px; display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 8px; }
    .link-title { font-weight: 900; font-size: 14px; color: #0C4A6E; }
    .link-btn { display: inline-block; padding: 5px 10px; border-radius: 7px; font-size: 12px; font-weight: 800; text-decoration: none; margin-right: 4px; }
    .link-top { background: #F1F5F9; color: #0F172A; border: 1px solid #CBD5E1; }
    .link-motor { background: #0284C7; color: #fff; }
    .link-choku { background: #16A34A; color: #fff; }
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


def build_teimemo_race_list(records: list[dict]) -> list[dict]:
    """app.py の出走表レコードから 艇メモ（teimemo.html）用の6艇リストを生成する"""
    race_list = []
    for i, b in enumerate(records[:6]):
        reg_class = str(b.get("reg_class") or "").strip()
        m_reg = re.search(r"(\d{4})", reg_class)
        m_cls = re.search(r"(A1|A2|B1|B2)", reg_class, re.IGNORECASE)
        reg = m_reg.group(1) if m_reg else str(b.get("reg") or b.get("reg_no") or b.get("toban") or "").strip()
        klass = m_cls.group(1).upper() if m_cls else str(b.get("klass") or b.get("class") or "B1").strip()
        try:
            frame = int(b.get("waku") or b.get("frame") or b.get("boat") or (i + 1))
        except (TypeError, ValueError):
            frame = i + 1
        race_list.append({
            "frame": frame,
            "reg": reg,
            "name": str(b.get("player") or b.get("name") or b.get("racer_name") or "").strip(),
            "branch": str(b.get("branch") or "").strip(),
            "klass": klass,
        })
    return race_list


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

    last_err = None
    for model_name in GEMINI_MODELS:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent?key={api_key}"
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=90) as resp:
                body = json.loads(resp.read().decode("utf-8"))
            candidates = body.get("candidates") or []
            if not candidates:
                raise RuntimeError(f"{model_name} から候補が返りませんでした。")
            text_out = "".join(
                p.get("text", "")
                for p in (candidates[0].get("content", {}).get("parts") or [])
            ).strip()
            cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", text_out, flags=re.IGNORECASE | re.DOTALL).strip()
            return json.loads(cleaned)
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", errors="replace")
            last_err = f"Gemini API HTTP {e.code} ({model_name}): {detail[:250]}"
            if e.code in (503, 429, 404, 504):
                continue
            raise RuntimeError(last_err) from e
        except (TimeoutError, urllib.error.URLError) as e:
            last_err = f"通信/タイムアウト ({model_name}): {e}"
            continue

    raise RuntimeError(f"すべてのモデルで失敗しました。最後のエラー: {last_err}")


def extract_entry_from_images(images: list[tuple[bytes, str]], api_key: str) -> dict:
    """BOAT RACE公式の出走表スクショ（1〜6号艇）を読み取る"""
    prompt = (
        "あなたは競艇（ボートレース）公式HPの『出走表』スクショ読取アシスタントです。"
        "添付された1枚または複数枚のスクショから、開催場・レース番号・1〜6号艇の選手情報を厳密なJSONのみで返してください。\n"
        "不明な項目はnullにしてください。\n"
        "スキーマ:\n"
        "{\n"
        '  "venue": "大村" or null,\n'
        '  "race_no": "12R" or null,\n'
        '  "boats": [\n'
        "    {\n"
        '      "waku": 1,\n'
        '      "player": "海老澤泰行",\n'
        '      "reg_class": "3952/A1",\n'
        '      "fl_text": "F0/L0",\n'
        '      "avg_st": 0.14,\n'
        '      "nat_rate": 6.77,\n'
        '      "motor_no": 31,\n'
        '      "motor_rate2": 42.5,\n'
        '      "series_results": "1-1-3-1"\n'
        "    }\n"
        "  ]\n"
        "}\n"
        "注意:\n"
        "- 選手名の空白は詰めてください。\n"
        "- fl_text は 'F0/L0' や 'F1/L0' の形式で返してください。\n"
        "- avg_st は数値（例: 0.14）、nat_rate は全国勝率の数値（例: 6.77）、motor_no は整数で返してください。"
    )
    return call_gemini_vision(images, prompt, api_key)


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
        '  },\n'
        '  "boats": [\n'
        '    {"waku": 1, "weight": 54.4, "ex_time": 6.79, "tilt": 0.0, "course": 1, "ex_st": "F.01"}\n'
        "  ]\n"
        "}\n"
        "スタート展示の並び順（上から1コース〜6コース）をcourseに反映し、"
        "フライング表示は 'F.01' のように先頭にFを付けてください。"
    )
    return call_gemini_vision(images, prompt, api_key)


def extract_motor_table_from_images(images: list[tuple[bytes, str]], api_key: str) -> dict:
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
        "- 選手名の空白は詰めてください。\n"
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
        out["wind_dir"] = "左横"
    elif "右横" in t or "→" in t:
        out["wind_dir"] = "右横"

    m_arrow = re.search(r"[↑↗→↘↓↙←↖]", t)
    if m_arrow:
        out["arrow"] = m_arrow.group(0)

    return out


def wind_arrow_for_dir(wind_dir: str, custom_arrow: str = "") -> str:
    if custom_arrow:
        return custom_arrow
    return {"向かい": "↓", "追い": "↑", "左横": "←", "右横": "→", "なし": "・"}.get(wind_dir, "↑")


def calc_boat_left_pct(course: int, ex_st_text: str) -> int:
    is_f, val = parse_ex_st_value(ex_st_text)
    line_pct = 84.0
    if val is None:
        return int(line_pct - 22 - (course - 1) * 2.0)
    if is_f:
        # Fは黄色い線(84%)を突き抜けて右側へ出る（Fが深いほど右へ）
        pos = line_pct + 4.0 + min(14.0, val * 140.0)
        return max(88, min(99, int(round(pos))))
    # 通常ST: 0.00で線際(約83%)、遅くなるほど左へ下がる
    pos = line_pct - 1.5 - (val * 260.0) - ((course - 1) * 1.2)
    return max(14, min(83, int(round(pos))))


def apply_boat_records(
    records: list[dict],
    target_venue: str,
    target_race: str,
    player_memos: dict,
    motor_memos: dict,
    motor_details: dict,
) -> int:
    applied = 0
    for rec in records:
        try:
            w = int(rec.get("waku", 0))
        except (TypeError, ValueError):
            continue
        if w not in range(1, 7):
            continue

        if rec.get("player"):
            p_name = str(rec["player"]).strip()
            st.session_state[f"player_{target_venue}_{target_race}_{w}"] = p_name
            p_key = norm_player_key(p_name)
            if rec.get("player_memo") is not None and p_key:
                pm = str(rec["player_memo"]).strip()
                if pm:
                    player_memos[p_key] = pm

        if rec.get("motor_no") is not None:
            try:
                m_no = int(rec["motor_no"])
                st.session_state[f"motor_{target_venue}_{target_race}_{w}"] = m_no
                if rec.get("motor_rate2") is not None:
                    r2 = float(rec["motor_rate2"])
                    existing = motor_details.get((target_venue, m_no), {})
                    if existing.get("motor_rate2") is None:
                        motor_details[(target_venue, m_no)] = {
                            **existing,
                            "motor_no": m_no,
                            "motor_rate2": r2,
                            "motor_rank": rank_from_rate2(r2),
                        }
                md = motor_details.get((target_venue, m_no))
                if md and rec.get("motor_rank") not in RANKS:
                    st.session_state[f"rank_{target_venue}_{target_race}_{w}"] = md.get("motor_rank", "中堅")
                if rec.get("motor_memo") is not None:
                    mm = str(rec["motor_memo"]).strip()
                    m_key = f"{target_venue}_{m_no}"
                    if mm:
                        motor_memos[m_key] = mm
            except (TypeError, ValueError):
                pass

        if rec.get("motor_rank") in RANKS:
            st.session_state[f"rank_{target_venue}_{target_race}_{w}"] = rec["motor_rank"]
        if rec.get("style") in STYLES:
            st.session_state[f"style_{target_venue}_{target_race}_{w}"] = rec["style"]
        if rec.get("reg_class"):
            st.session_state[f"reg_{target_venue}_{target_race}_{w}"] = str(rec["reg_class"]).strip()
        if rec.get("fl_text"):
            st.session_state[f"fl_{target_venue}_{target_race}_{w}"] = str(rec["fl_text"]).strip()
        if rec.get("series_results"):
            st.session_state[f"series_{target_venue}_{target_race}_{w}"] = str(rec["series_results"]).strip()
        if rec.get("ex_st"):
            st.session_state[f"ex_st_{target_venue}_{target_race}_{w}"] = str(rec["ex_st"]).strip().upper()

        for field, key_prefix, caster in [
            ("avg_st", "st", float),
            ("nat_rate", "nat", float),
            ("weight", "weight", float),
            ("ex_time", "ex", float),
            ("tilt", "tilt", float),
            ("course", "course", int),
        ]:
            if rec.get(field) is not None and str(rec[field]).strip() != "":
                try:
                    st.session_state[f"{key_prefix}_{target_venue}_{target_race}_{w}"] = caster(rec[field])
                except (TypeError, ValueError):
                    pass
        applied += 1
    return applied


# ヘッダー
st.markdown(
    """
    <div class="kb-hero">
        <div class="kb-hero-title">艇メモ（競艇日和×テレボート風 予想ノート）</div>
        <div class="kb-hero-desc">公式リンク集・出走表/モーター前検/直前スクショAI読取・備考メモ</div>
    </div>
    """,
    unsafe_allow_html=True,
)

base_master = load_motors_csv("data/motors.csv")
session_master = st.session_state.setdefault("session_motors", {})
merged_master = {**base_master, **session_master}

motor_details: dict[tuple[str, int], dict] = st.session_state.setdefault("motor_details", {})
player_memos: dict[str, str] = st.session_state.setdefault("player_memos", {})
motor_memos: dict[str, str] = st.session_state.setdefault("motor_memos", {})

# ウィジェット生成前に予約済みの場・R・風向・風速を反映
if "pending_venue_idx" in st.session_state:
    st.session_state["ctrl_venue_idx"] = st.session_state.pop("pending_venue_idx")
if "pending_race_no" in st.session_state:
    st.session_state["ctrl_race_no"] = st.session_state.pop("pending_race_no")
if "pending_wind_dir" in st.session_state:
    st.session_state["ctrl_wind_dir"] = st.session_state.pop("pending_wind_dir")
if "pending_wind_speed" in st.session_state:
    st.session_state["ctrl_wind_speed"] = st.session_state.pop("pending_wind_speed")

# コントロールバー
with st.container(border=True):
    c_v, c_r, c_wd, c_ws, c_b, c_f = st.columns([1.9, 0.9, 1.1, 1.0, 1.1, 1.1])
    venue_idx = c_v.selectbox(
        "開催場（24場）",
        options=list(range(len(VENUES_24))),
        format_func=lambda i: f"{i + 1:02d} {VENUES_24[i]}",
        index=23,
        key="ctrl_venue_idx",
    )
    venue = VENUES_24[venue_idx]
    race_no = c_r.selectbox("R", [f"{i}R" for i in range(1, 13)], key="ctrl_race_no")
    wind_dir = c_wd.selectbox("風向", WIND_DIRS, key="ctrl_wind_dir")
    wind_speed = c_ws.number_input("風速(m)", 0.0, 15.0, 2.0, step=1.0, key="ctrl_wind_speed")
    bio_enabled = c_b.toggle("バイオ補正", value=True, key="ctrl_bio")
    f_penalty_enabled = c_f.toggle("F持ち減点", value=False, key="ctrl_f_pen")

wx_meta = st.session_state.setdefault(
    f"wx_meta_{venue}_{race_no}",
    {"time_label": f"{race_no}時点", "weather": "曇り", "air_temp": "2.0℃", "water_temp": "7.0℃", "wave_height": "1cm", "arrow": ""},
)

for waku, dp, dm, ds, dex, dtil, dw, dn, dsr, dreg, dfl, dst, dex_st, dcourse in DEFAULTS:
    st.session_state.setdefault(f"player_{venue}_{race_no}_{waku}", dp)
    st.session_state.setdefault(f"motor_{venue}_{race_no}_{waku}", dm)
    st.session_state.setdefault(f"rank_{venue}_{race_no}_{waku}", infer_motor_rank(merged_master.get((venue, dm))))
    st.session_state.setdefault(f"style_{venue}_{race_no}_{waku}", ds)
    st.session_state.setdefault(f"ex_{venue}_{race_no}_{waku}", dex)
    st.session_state.setdefault(f"tilt_{venue}_{race_no}_{waku}", dtil)
    st.session_state.setdefault(f"weight_{venue}_{race_no}_{waku}", dw)
    st.session_state.setdefault(f"nat_{venue}_{race_no}_{waku}", dn)
    st.session_state.setdefault(f"series_{venue}_{race_no}_{waku}", dsr)
    st.session_state.setdefault(f"reg_{venue}_{race_no}_{waku}", dreg)
    st.session_state.setdefault(f"fl_{venue}_{race_no}_{waku}", dfl)
    st.session_state.setdefault(f"st_{venue}_{race_no}_{waku}", dst)
    st.session_state.setdefault(f"ex_st_{venue}_{race_no}_{waku}", dex_st)
    st.session_state.setdefault(f"course_{venue}_{race_no}_{waku}", dcourse)

tab_pred, tab_entry, tab_choku, tab_memo, tab_links = st.tabs([
    "🏆 予想・買い目",
    "📋 出走・取込",
    "⏱ 直前情報（展示）",
    "📝 備考・機力一覧",
    "🔗 公式リンク",
])

# --- タブ2: 出走・取込 ---
with tab_entry:
    t_entry_ocr, t_mot, t_json, t_hp, t_pdf = st.tabs([
        "出走表スクショAI",
        "モーター・前検評価",
        "JSON/CSV取込",
        "公式HPコピペ",
        "出走表PDF",
    ])

    with t_entry_ocr:
        st.markdown("#### 出走表スクショから自動反映（Gemini Vision・複数枚OK）")
        st.caption("公式HPの出走表（1〜6号艇）スクショをアップすると、選手名・登録番号/級別・F/L・平均ST・全国勝率・モーターNo・今節成績を一括反映します。")
        up_entry_imgs = st.file_uploader(
            "出走表のスクショを選択（複数枚OK）",
            type=["png", "jpg", "jpeg", "webp"],
            accept_multiple_files=True,
            key=f"up_entry_imgs_{venue}_{race_no}",
        )
        auto_sw_entry = st.checkbox("スクショ内の開催場・Rに自動切替する", value=True, key="chk_entry_auto_sw")
        if not get_gemini_api_key():
            st.text_input(
                "Gemini APIキー（Secrets未設定時のみ）",
                type="password",
                key="runtime_gemini_api_key",
            )
        if st.button("スクショから出走表を自動反映", type="primary", key=f"btn_entry_ocr_{venue}_{race_no}"):
            api_key = get_gemini_api_key()
            if not up_entry_imgs:
                st.warning("スクショ画像を1枚以上選択してください。")
            elif not api_key:
                st.warning("Streamlit Secrets に GEMINI_API_KEY を設定するか、上の入力欄にキーを入れてください。")
            else:
                try:
                    with st.spinner("出走表を解析中（最大90秒）..."):
                        img_payload = [(f.getvalue(), f.type or "image/png") for f in up_entry_imgs]
                        parsed_e = extract_entry_from_images(img_payload, api_key)

                    det_v = normalize_venue_name(parsed_e.get("venue", ""))
                    det_r = str(parsed_e.get("race_no") or "").strip().upper()
                    target_v = det_v if (auto_sw_entry and det_v in VENUES_24) else venue
                    target_r = det_r if (auto_sw_entry and det_r in [f"{i}R" for i in range(1, 13)]) else race_no

                    if auto_sw_entry and det_v in VENUES_24:
                        st.session_state["pending_venue_idx"] = VENUES_24.index(det_v)
                    if auto_sw_entry and det_r in [f"{i}R" for i in range(1, 13)]:
                        st.session_state["pending_race_no"] = det_r

                    boat_recs = parsed_e.get("boats") or []
                    cnt = apply_boat_records(boat_recs, target_v, target_r, player_memos, motor_memos, motor_details)

                    # 艇メモ（pages/2_艇メモ.py）へ自動連動
                    st.session_state["current_race"] = build_teimemo_race_list(boat_recs)

                    st.success(f"{target_v} {target_r} に出走表 {cnt}艇分を反映しました！")
                    st.rerun()
                except Exception as e:
                    st.error(f"出走表解析エラー: {e}")

    with t_mot:
        st.markdown("#### モーター・ボート・前検タイム評価（スクショAI読取 ＆ テキスト）")
        st.caption("公式HPの『モーター・ボート・前検タイム』順位表スクショを1〜複数枚アップすると、2連率・前検タイム・ランクを自動反映します。")
        up_motor_imgs = st.file_uploader(
            "モーター・前検タイム表のスクショを選択（複数枚OK）",
            type=["png", "jpg", "jpeg", "webp"],
            accept_multiple_files=True,
            key=f"up_motor_imgs_{venue}",
        )
        use_img_venue = st.checkbox("スクショ内の開催場名（例: まるがめ→丸亀）に自動切替する", value=True, key="chk_motor_auto_venue")
        if not get_gemini_api_key():
            st.text_input(
                "Gemini APIキー（Secrets未設定時のみ）",
                type="password",
                key="runtime_gemini_api_key",
            )
        if st.button("スクショからモーター・前検タイムを自動反映", type="primary", key=f"btn_motor_ocr_{venue}"):
            api_key = get_gemini_api_key()
            if not up_motor_imgs:
                st.warning("スクショ画像を1枚以上選択してください。")
            elif not api_key:
                st.warning("Streamlit Secrets に GEMINI_API_KEY を設定するか、上の入力欄にキーを入れてください。")
            else:
                try:
                    with st.spinner("モーター・前検タイム表を解析中（最大90秒）..."):
                        img_payload = [(f.getvalue(), f.type or "image/png") for f in up_motor_imgs]
                        parsed_m = extract_motor_table_from_images(img_payload, api_key)

                    detected_v = normalize_venue_name(parsed_m.get("venue", ""))
                    target_v = detected_v if (use_img_venue and detected_v in VENUES_24) else venue
                    if use_img_venue and detected_v in VENUES_24:
                        st.session_state["pending_venue_idx"] = VENUES_24.index(detected_v)

                    rows = parsed_m.get("rows") or []
                    saved_cnt = 0
                    for r in rows:
                        try:
                            m_no = int(r.get("motor_no"))
                        except (TypeError, ValueError):
                            continue
                        m_rate = float(r["motor_rate2"]) if r.get("motor_rate2") is not None else None
                        b_no = int(r["boat_no"]) if r.get("boat_no") is not None else None
                        b_rate = float(r["boat_rate2"]) if r.get("boat_rate2") is not None else None
                        z_time = float(r["zenken_time"]) if r.get("zenken_time") is not None else None
                        r_ord = int(r["rank_order"]) if r.get("rank_order") is not None else None
                        p_nm = norm_player_key(r.get("player", ""))
                        m_rank = rank_from_rate2(m_rate)

                        motor_details[(target_v, m_no)] = {
                            "rank_order": r_ord,
                            "motor_no": m_no,
                            "motor_rate2": m_rate,
                            "boat_no": b_no,
                            "boat_rate2": b_rate,
                            "zenken_time": z_time,
                            "player": p_nm,
                            "player_class": str(r.get("player_class", "")),
                            "motor_rank": m_rank,
                        }
                        session_master[(target_v, m_no)] = {
                            "rate2": m_rate or 35.0,
                            "comment": f"2連{m_rate:.1f}% 前検{z_time:.2f}" if (m_rate and z_time) else "",
                        }
                        m_key = f"{target_v}_{m_no}"
                        if m_key not in motor_memos and m_rate is not None:
                            rk_txt = f"{r_ord}位/" if r_ord else ""
                            zk_txt = f" 前検{z_time:.2f}" if z_time else ""
                            motor_memos[m_key] = f"{rk_txt}2連{m_rate:.1f}%{zk_txt}"

                        for w in range(1, 7):
                            if st.session_state.get(f"motor_{target_v}_{race_no}_{w}") == m_no:
                                st.session_state[f"rank_{target_v}_{race_no}_{w}"] = m_rank
                        saved_cnt += 1

                    st.success(f"{target_v} のモーター・前検データを {saved_cnt}件 反映しました！")
                    st.rerun()
                except Exception as e:
                    st.error(f"モーター表解析エラー: {e}")

        st.divider()
        mot_text = st.text_area("テキスト手入力（例: 38 54.3 前検6.65 超抜）", height=100, key=f"mt_{venue}_{race_no}")
        if st.button("テキスト評価を反映", key=f"btn_mt_{venue}_{race_no}"):
            parsed_lines = parse_motor_lines(venue, mot_text)
            session_master.update(parsed_lines)
            for (v_k, m_k), info in parsed_lines.items():
                r2 = info.get("rate2")
                m_rank = rank_from_rate2(r2)
                motor_details[(v_k, m_k)] = {
                    **motor_details.get((v_k, m_k), {}),
                    "motor_no": m_k,
                    "motor_rate2": r2,
                    "motor_rank": m_rank,
                }
                for w in range(1, 7):
                    if st.session_state.get(f"motor_{v_k}_{race_no}_{w}") == m_k:
                        st.session_state[f"rank_{v_k}_{race_no}_{w}"] = m_rank
            st.rerun()

    with t_json:
        st.markdown("#### 外部で作った JSON / CSV を一括反映")
        up_data = st.file_uploader("JSON または CSV を選択", type=["json", "csv"], key=f"up_json_csv_{venue}_{race_no}")
        raw_text_in = st.text_area("または JSON を直接貼り付け", height=130, key=f"raw_json_{venue}_{race_no}")

        template_obj = {
            "venue": venue,
            "race_no": race_no,
            "wind_dir": wind_dir,
            "wind_speed": wind_speed,
            "boats": [
                {
                    "waku": w,
                    "player": st.session_state[f"player_{venue}_{race_no}_{w}"],
                    "motor_no": st.session_state[f"motor_{venue}_{race_no}_{w}"],
                    "motor_rank": st.session_state[f"rank_{venue}_{race_no}_{w}"],
                    "style": st.session_state[f"style_{venue}_{race_no}_{w}"],
                    "reg_class": st.session_state[f"reg_{venue}_{race_no}_{w}"],
                    "fl_text": st.session_state[f"fl_{venue}_{race_no}_{w}"],
                    "avg_st": st.session_state[f"st_{venue}_{race_no}_{w}"],
                    "nat_rate": st.session_state[f"nat_{venue}_{race_no}_{w}"],
                    "series_results": st.session_state[f"series_{venue}_{race_no}_{w}"],
                    "weight": st.session_state[f"weight_{venue}_{race_no}_{w}"],
                    "ex_time": st.session_state[f"ex_{venue}_{race_no}_{w}"],
                    "tilt": st.session_state[f"tilt_{venue}_{race_no}_{w}"],
                    "course": st.session_state[f"course_{venue}_{race_no}_{w}"],
                    "ex_st": st.session_state[f"ex_st_{venue}_{race_no}_{w}"],
                    "player_memo": player_memos.get(norm_player_key(st.session_state[f"player_{venue}_{race_no}_{w}"]), ""),
                    "motor_memo": motor_memos.get(f"{venue}_{st.session_state[f'motor_{venue}_{race_no}_{w}']}", ""),
                }
                for w in range(1, 7)
            ],
        }
        st.download_button(
            "現在のレースをJSONテンプレとしてDL",
            data=json.dumps(template_obj, ensure_ascii=False, indent=2).encode("utf-8"),
            file_name=f"teimei_{venue}_{race_no}.json",
            mime="application/json",
        )

        if st.button("JSON / CSV を反映", type="primary", key=f"btn_json_csv_{venue}_{race_no}"):
            try:
                records: list[dict] = []
                meta_venue = meta_race = meta_wd = meta_ws = None
                src = None
                if up_data is not None:
                    content = up_data.getvalue().decode("utf-8-sig")
                    if up_data.name.lower().endswith(".csv"):
                        records = pd.read_csv(pd.io.common.StringIO(content)).to_dict(orient="records")
                    else:
                        src = json.loads(content)
                elif raw_text_in.strip():
                    src = json.loads(raw_text_in)

                if isinstance(src, dict):
                    meta_venue = src.get("venue")
                    meta_race = src.get("race_no")
                    meta_wd = src.get("wind_dir")
                    meta_ws = src.get("wind_speed")
                    records = src.get("boats", [])
                elif isinstance(src, list):
                    records = src

                if not records:
                    st.warning("読み込める艇データがありませんでした。")
                else:
                    target_v = meta_venue if meta_venue in VENUES_24 else venue
                    target_r = meta_race if meta_race in [f"{i}R" for i in range(1, 13)] else race_no
                    if meta_venue in VENUES_24:
                        st.session_state["pending_venue_idx"] = VENUES_24.index(meta_venue)
                    if meta_race in [f"{i}R" for i in range(1, 13)]:
                        st.session_state["pending_race_no"] = meta_race
                    if meta_wd in WIND_DIRS:
                        st.session_state["pending_wind_dir"] = meta_wd
                    if meta_ws is not None:
                        st.session_state["pending_wind_speed"] = float(meta_ws)
                    cnt = apply_boat_records(records, target_v, target_r, player_memos, motor_memos, motor_details)
                    st.session_state["current_race"] = build_teimemo_race_list(records)
                    st.success(f"{target_v} {target_r} に {cnt}艇分を反映しました。")
                    st.rerun()
            except Exception as e:
                st.error(f"取込エラー: {e}")

    with t_hp:
        entry_text = st.text_area("1〜6号艇を貼り付け", height=150, key=f"et_{venue}_{race_no}")
        if st.button("出走表を反映", type="primary", key=f"btn_et_{venue}_{race_no}"):
            parsed = parse_entry_lines(entry_text)
            if parsed:
                apply_boat_records(parsed, venue, race_no, player_memos, motor_memos, motor_details)
                st.session_state["current_race"] = build_teimemo_race_list(parsed)
                st.rerun()
    with t_pdf:
        up_pdf = st.file_uploader("出走表PDF", type=["pdf"], key=f"up_pdf_{venue}_{race_no}")
        if up_pdf is not None:
            st.text_area("抽出テキスト", value=extract_text_from_pdf(up_pdf.getvalue()), height=120)

    st.divider()
    for waku in range(1, 7):
        p_name = st.session_state[f"player_{venue}_{race_no}_{waku}"]
        m_no = st.session_state[f"motor_{venue}_{race_no}_{waku}"]
        md = motor_details.get((venue, m_no), {})
        p_key = norm_player_key(p_name)
        m_key = f"{venue}_{m_no}"
        rate_badge = f" / 2連{md['motor_rate2']:.1f}% 前検{md['zenken_time']:.2f}" if (md.get("motor_rate2") and md.get("zenken_time")) else ""
        with st.expander(f"{waku}号艇：{p_name}（機{m_no}{rate_badge}）", expanded=(waku <= 2)):
            c1, c2, c3, c4 = st.columns([2, 1.1, 1.2, 1.4])
            c1.text_input("選手", key=f"player_{venue}_{race_no}_{waku}")
            c2.number_input("機No", 1, 150, 1, key=f"motor_{venue}_{race_no}_{waku}")
            c3.selectbox("機力", RANKS, key=f"rank_{venue}_{race_no}_{waku}")
            c4.selectbox("決まり手", STYLES, key=f"style_{venue}_{race_no}_{waku}")

            c5, c6, c7, c8 = st.columns([1.1, 1.1, 1.2, 2.6])
            c5.text_input("F/L", key=f"fl_{venue}_{race_no}_{waku}")
            c6.number_input("平均ST", 0.01, 0.50, step=0.01, format="%.2f", key=f"st_{venue}_{race_no}_{waku}")
            c7.number_input("全国勝率", 1.00, 10.00, step=0.01, format="%.2f", key=f"nat_{venue}_{race_no}_{waku}")
            c8.text_input("今節成績", key=f"series_{venue}_{race_no}_{waku}")

            mc1, mc2 = st.columns(2)
            new_pm = mc1.text_input(f"選手メモ（{p_name}）", value=player_memos.get(p_key, ""), key=f"pm_{venue}_{race_no}_{waku}_{p_key}")
            new_mm = mc2.text_input(f"モーターメモ（{venue} 機{m_no}）", value=motor_memos.get(m_key, ""), key=f"mm_{venue}_{race_no}_{waku}_{m_key}")
            if p_key:
                if new_pm.strip():
                    player_memos[p_key] = new_pm.strip()
                elif p_key in player_memos:
                    del player_memos[p_key]
            if new_mm.strip():
                motor_memos[m_key] = new_mm.strip()
            elif m_key in motor_memos:
                del motor_memos[m_key]

# --- タブ3: 直前情報 ---
with tab_choku:
    col_cz1, col_cz2, col_cz3 = st.columns(3, gap="medium")

    with col_cz1:
        st.markdown("#### ① 展示タイム・体重・チルト")
        cz_text = st.text_area("直前情報コピペ欄", height=150, key=f"cz_{venue}_{race_no}")
        if st.button("① 展示を反映", type="primary", key=f"btn_cz_{venue}_{race_no}"):
            parsed_ex = parse_ex_table_paste(cz_text) or parse_chokuzen_text(cz_text)
            if parsed_ex:
                apply_boat_records(parsed_ex, venue, race_no, player_memos, motor_memos, motor_details)
                st.rerun()
            else:
                st.warning("読み取れませんでした。")

    with col_cz2:
        st.markdown("#### ② スタート展示（並び・ST）")
        st_ex_text = st.text_area("例: 1 F.01 / 2 .09 / 3 .01", height=150, key=f"stex_area_{venue}_{race_no}")
        if st.button("② スタート展示を反映", type="primary", key=f"btn_stex_{venue}_{race_no}"):
            parsed_st = parse_start_ex_paste(st_ex_text)
            if parsed_st:
                apply_boat_records(parsed_st, venue, race_no, player_memos, motor_memos, motor_details)
                st.rerun()
            else:
                st.warning("読み取れませんでした。")

    with col_cz3:
        st.markdown("#### ③ 水面気象情報（風速・風向）")
        wx_text = st.text_area("例: 気温 2.0℃ 曇り 風速 2m 水温 7.0℃ 波高 1cm", height=150, key=f"wx_area_{venue}_{race_no}")
        if st.button("③ 気象情報を反映", type="primary", key=f"btn_wx_{venue}_{race_no}"):
            parsed_wx = parse_weather_paste(wx_text)
            if parsed_wx:
                if "wind_speed" in parsed_wx:
                    st.session_state["pending_wind_speed"] = parsed_wx["wind_speed"]
                if "wind_dir" in parsed_wx and parsed_wx["wind_dir"] in WIND_DIRS:
                    st.session_state["pending_wind_dir"] = parsed_wx["wind_dir"]
                for k in ["time_label", "weather", "air_temp", "water_temp", "wave_height", "arrow"]:
                    if k in parsed_wx:
                        wx_meta[k] = parsed_wx[k]
                st.rerun()
            else:
                st.warning("風速などを読み取れませんでした。")

    with st.container(border=True):
        st.markdown("#### ④ 直前情報スクショから自動反映（Gemini Vision・複数枚OK）")
        st.caption("直前情報・スタート展示・水面気象のスクショを選んで押すだけで一括反映します。")
        up_imgs = st.file_uploader(
            "スクショ画像を選択（PNG / JPG / WEBP）",
            type=["png", "jpg", "jpeg", "webp"],
            accept_multiple_files=True,
            key=f"up_choku_imgs_{venue}_{race_no}",
        )
        if not get_gemini_api_key():
            st.text_input(
                "Gemini APIキー（Secrets未設定時のみ）",
                type="password",
                key="runtime_gemini_api_key",
            )
        if st.button("④ スクショを解析して反映", type="primary", key=f"btn_ocr_imgs_{venue}_{race_no}"):
            api_key = get_gemini_api_key()
            if not up_imgs:
                st.warning("スクショ画像を1枚以上選択してください。")
            elif not api_key:
                st.warning("Streamlit Secrets に GEMINI_API_KEY を設定するか、上の入力欄にキーを入れてください。")
            else:
                try:
                    with st.spinner("スクショを解析中（最大90秒）..."):
                        img_payload = [(f.getvalue(), f.type or "image/png") for f in up_imgs]
                        parsed_all = extract_chokuzen_from_images(img_payload, api_key)

                    wx_data = parsed_all.get("weather") or {}
                    if wx_data.get("wind_speed") is not None:
                        st.session_state["pending_wind_speed"] = float(wx_data["wind_speed"])
                    if wx_data.get("wind_dir") in WIND_DIRS:
                        st.session_state["pending_wind_dir"] = wx_data["wind_dir"]
                    for k in ["time_label", "weather", "air_temp", "water_temp", "wave_height", "arrow"]:
                        if wx_data.get(k):
                            wx_meta[k] = str(wx_data[k])

                    boat_recs = parsed_all.get("boats") or []
                    cnt = apply_boat_records(boat_recs, venue, race_no, player_memos, motor_memos, motor_details)
                    st.success(f"スクショから {cnt}艇分と気象情報を反映しました。")
                    st.rerun()
                except Exception as e:
                    st.error(f"スクショ解析エラー: {e}")

    st.divider()
    for waku in range(1, 7):
        cc1, cc2, cc3, cc4, cc5, cc6 = st.columns([1.8, 1.1, 1.1, 1.0, 1.0, 1.1])
        cc1.markdown(f"**{waku}号艇 {st.session_state[f'player_{venue}_{race_no}_{waku}']}**")
        cc2.number_input("体重", 45.0, 65.0, step=0.1, format="%.1f", key=f"weight_{venue}_{race_no}_{waku}")
        cc3.number_input("展示", 6.40, 7.20, step=0.01, format="%.2f", key=f"ex_{venue}_{race_no}_{waku}")
        cc4.number_input("チルト", -0.5, 3.0, step=0.5, format="%.1f", key=f"tilt_{venue}_{race_no}_{waku}")
        cc5.number_input("進入", 1, 6, step=1, key=f"course_{venue}_{race_no}_{waku}")
        cc6.text_input("展示ST", key=f"ex_st_{venue}_{race_no}_{waku}")

# 収集
venue_zenkens = [
    float(info["zenken_time"])
    for (v_k, _), info in motor_details.items()
    if v_k == venue and info.get("zenken_time") is not None
]
venue_best_zenken = min(venue_zenkens) if venue_zenkens else None

boats = []
for waku in range(1, 7):
    p_name = st.session_state[f"player_{venue}_{race_no}_{waku}"]
    m_no = st.session_state[f"motor_{venue}_{race_no}_{waku}"]
    p_key = norm_player_key(p_name)
    m_key = f"{venue}_{m_no}"
    md = motor_details.get((venue, m_no), {})
    m_rate2 = md.get("motor_rate2")
    if m_rate2 is None and (venue, m_no) in merged_master:
        m_rate2 = merged_master[(venue, m_no)].get("rate2")

    boats.append({
        "waku": waku,
        "player": p_name,
        "motor_no": m_no,
        "motor_rank": st.session_state[f"rank_{venue}_{race_no}_{waku}"],
        "motor_rate2": m_rate2,
        "motor_order": md.get("rank_order"),
        "boat_no": md.get("boat_no"),
        "boat_rate2": md.get("boat_rate2"),
        "zenken_time": md.get("zenken_time"),
        "style": st.session_state[f"style_{venue}_{race_no}_{waku}"],
        "ex_time": st.session_state[f"ex_{venue}_{race_no}_{waku}"],
        "tilt": st.session_state[f"tilt_{venue}_{race_no}_{waku}"],
        "weight": st.session_state[f"weight_{venue}_{race_no}_{waku}"],
        "nat_rate": st.session_state[f"nat_{venue}_{race_no}_{waku}"],
        "series_results": st.session_state[f"series_{venue}_{race_no}_{waku}"],
        "reg_class": st.session_state[f"reg_{venue}_{race_no}_{waku}"],
        "fl_text": st.session_state[f"fl_{venue}_{race_no}_{waku}"],
        "avg_st": st.session_state[f"st_{venue}_{race_no}_{waku}"],
        "ex_st": st.session_state[f"ex_st_{venue}_{race_no}_{waku}"],
        "course": st.session_state[f"course_{venue}_{race_no}_{waku}"],
        "player_memo": player_memos.get(p_key, ""),
        "motor_memo": motor_memos.get(m_key, ""),
    })

ranked = calc_scores(
    boats,
    venue=venue,
    wind_dir=wind_dir,
    wind_speed=wind_speed,
    bio_enabled=bio_enabled,
    f_penalty_enabled=f_penalty_enabled,
    best_zenken=venue_best_zenken,
)
race_label, race_reason = judge_race_type(ranked, venue=venue)
scenario = suggest_scenario(ranked, venue=venue, wind_dir=wind_dir, wind_speed=wind_speed)
formations = suggest_formations(ranked, venue=venue, bio_enabled=bio_enabled)

# --- タブ1: 予想・買い目 ---
with tab_pred:
    b_cls = "kb-b-honmei" if race_label == "本命レース" else "kb-b-ana"
    box_cls = "kb-honmei" if race_label == "本命レース" else "kb-ana"
    st.markdown(
        f"<div class='{box_cls}'><span class='kb-badge {b_cls}'>{race_label}</span>"
        f"<span style='font-weight:800;'>{race_reason}</span>"
        f"<div style='margin-top:5px;font-size:13px;'>💡 {scenario}</div></div>",
        unsafe_allow_html=True,
    )

    left_col, right_col = st.columns([1.15, 1.0], gap="large")

    with left_col:
        st.markdown(f"#### 📊 {venue} {race_no} 予想ランキング")
        for idx, b in enumerate(ranked, start=1):
            mark = "◎" if idx == 1 else ("○" if idx == 2 else ("▲" if idx == 3 else "△"))
            bg = WAKU_COLORS[b["waku"]]
            fg = "#0F172A" if b["waku"] in (1, 5) else "#FFFFFF"
            f_html = f"<span class='kb-f-alert'>⚠F{b['f_count']}</span>" if b["f_count"] > 0 else ""
            st_html = f"<span class='kb-f-alert'>{b['st_tag']}</span>" if b["st_tag"] else ""

            m_rate_txt = f" {b['motor_rate2']:.1f}%" if b.get("motor_rate2") is not None else ""
            m_ord_txt = f"/{b['motor_order']}位" if b.get("motor_order") is not None else ""
            motor_chip = f"<span class='kb-chip-motor'>⚙機{b['motor_no']}({b['motor_rank']}{m_rate_txt}{m_ord_txt})</span>"
            zk_chip = f"<span class='kb-chip-zk'>前検 {b['zenken_time']:.2f}</span>" if b.get("zenken_time") is not None else ""
            boat_chip = (
                f"<span class='kb-chip'>艇{b['boat_no']}({b['boat_rate2']:.1f}%)</span>"
                if (b.get("boat_no") is not None and b.get("boat_rate2") is not None)
                else ""
            )

            pm_html = f"<span class='kb-memo-player'>👤{b['player_memo']}</span>" if b["player_memo"] else ""
            mm_html = f"<span class='kb-memo-motor'>📝{b['motor_memo']}</span>" if b["motor_memo"] else ""
            st.markdown(
                f"<div class='kb-compact-card'><div style='display:flex;align-items:flex-start;'>"
                f"<span class='kb-waku' style='background:{bg};color:{fg};'>{b['waku']}</span>"
                f"<div><div style='font-size:14px;font-weight:800;'>{mark} {b['player']}{f_html}{st_html}</div>"
                f"<div>{motor_chip}{zk_chip}{boat_chip}</div>"
                f"<div><span class='kb-chip'>展示 {b['ex_time']:.2f}</span><span class='kb-chip'>ﾁﾙﾄ {b['tilt']:+.1f}</span>"
                f"<span class='kb-chip'>展示ST {b['ex_st']}</span><span class='kb-chip'>進入 {b['course']}C</span></div>"
                f"<div>{pm_html}{mm_html}</div></div></div>"
                f"<div class='kb-score-val'>{b['score']:.1f}<span style='font-size:10px;color:#64748B;'> pt</span></div></div>",
                unsafe_allow_html=True,
            )

    with right_col:
        st.markdown("#### 🎯 フォーメーション（テレボート風）")
        parts = [p.strip() for p in formations["formation_3t"].split("-")]
        s1 = {int(c) for c in parts[0] if c.isdigit()} if len(parts) > 0 else set()
        s2 = {int(c) for c in parts[1] if c.isdigit()} if len(parts) > 1 else set()
        s3 = {int(c) for c in parts[2] if c.isdigit()} if len(parts) > 2 else set()
        combos = [f"{a}-{b}-{c}" for a in sorted(s1) for b in sorted(s2) for c in sorted(s3) if len({a, b, c}) == 3]

        def row_html(label, sel):
            cells = []
            for w in range(1, 7):
                if w in sel:
                    bg = WAKU_COLORS[w]
                    fg = "#0F172A" if w in (1, 5) else "#FFFFFF"
                    cells.append(f"<div class='tb-cell'><span class='tb-ball tb-ball-on' style='background:{bg};color:{fg};'>{w}</span></div>")
                else:
                    cells.append(f"<div class='tb-cell'><span class='tb-ball'>{w}</span></div>")
            return f"<div class='tb-grid'><div class='tb-row-label'>{label}</div>{''.join(cells)}</div>"

        st.markdown(
            f"<div class='tb-sheet'><div class='tb-sheet-head'><span>3連単</span><span>{formations['pattern']}</span></div>"
            f"{row_html('1着', s1)}{row_html('2着', s2)}{row_html('3着', s3)}"
            f"<div class='tb-points-bar'><span>{formations['formation_3t']}</span><span>{len(combos)}点 (¥{len(combos)*100:,})</span></div></div>",
            unsafe_allow_html=True,
        )

        arrow_ch = wind_arrow_for_dir(wind_dir, wx_meta.get("arrow", ""))
        wind_label = f"風速 {wind_speed:.0f}m" if float(wind_speed).is_integer() else f"風速 {wind_speed:.1f}m"
        st.markdown(
            f"<div class='wx-card'>"
            f"<div class='wx-head'>水面気象情報 {wx_meta.get('time_label', race_no + '時点')}</div>"
            f"<div class='wx-body'>"
            f"<div class='wx-top-row'>"
            f"<div class='wx-box'>気温 {wx_meta.get('air_temp', '2.0℃')}</div>"
            f"<div class='wx-box'>{wx_meta.get('weather', '曇り')}</div>"
            f"</div>"
            f"<div class='wx-wind-wrap'>"
            f"<div class='wx-wind-box'>{wind_label}（{wind_dir}）</div>"
            f"<div class='wx-arrow'>{arrow_ch}</div>"
            f"</div>"
            f"<div class='wx-marks'><span>▲</span><span>▲</span></div>"
            f"<div class='wx-top-row' style='margin-bottom:0;'>"
            f"<div class='wx-box'>水温 {wx_meta.get('water_temp', '7.0℃')}</div>"
            f"<div class='wx-box'>波高 {wx_meta.get('wave_height', '1cm')}</div>"
            f"</div>"
            f"</div>"
            f"<div class='wx-stand'>スタンド</div>"
            f"</div>",
            unsafe_allow_html=True,
        )

        st_rows = []
        for b in sorted(boats, key=lambda x: x["course"]):
            w = b["waku"]
            bg = WAKU_COLORS[w]
            fg = "#0F172A" if w in (1, 5) else "#FFFFFF"
            is_f, _ = parse_ex_st_value(b["ex_st"])
            st_cls = "st-f" if is_f else ""
            boat_left = calc_boat_left_pct(b["course"], b["ex_st"])
            st_rows.append(
                f"<div class='st-row'>"
                f"<div class='st-waku' style='background:{bg};color:{fg};'>{w}</div>"
                f"<div class='st-lane'><div class='st-line'></div>"
                f"<div class='st-boat' style='background:{bg};color:{fg};position:absolute;left:{boat_left}%;transform:translateX(-85%);'>🚤 {w}</div></div>"
                f"<div class='st-val {st_cls}'>{b['ex_st']}</div></div>"
            )
        st.markdown(
            f"<div class='st-board'><div class='st-head'>スタート展示（並び・ST）</div>{''.join(st_rows)}</div>",
            unsafe_allow_html=True,
        )

# --- タブ4: 備考・機力一覧 ---
with tab_memo:
    st.markdown(f"##### ⚙ {venue} モーター2連率・前検タイム取込一覧")
    venue_motor_rows = [
        {
            "順位": info.get("rank_order"),
            "機No": m_no,
            "評価": info.get("motor_rank"),
            "機2連率(%)": info.get("motor_rate2"),
            "前検タイム": info.get("zenken_time"),
            "艇No": info.get("boat_no"),
            "艇2連率(%)": info.get("boat_rate2"),
            "担当選手": info.get("player"),
        }
        for (v_k, m_no), info in sorted(motor_details.items(), key=lambda x: (x[1].get("rank_order") or 999, x[0][1]))
        if v_k == venue
    ]
    if venue_motor_rows:
        st.dataframe(pd.DataFrame(venue_motor_rows), hide_index=True, use_container_width=True)
    else:
        st.caption("まだこの場のモーター表スクショは取り込まれていません（『📋 出走・取込 → モーター・前検評価』から取込可能）。")

    st.divider()
    c_l, c_r = st.columns(2)
    with c_l:
        st.markdown("##### 👤 選手メモ")
        st.dataframe(pd.DataFrame([{"選手": k, "メモ": v} for k, v in sorted(player_memos.items())]), hide_index=True, use_container_width=True)
    with c_r:
        st.markdown("##### 📝 モーターメモ")
        st.dataframe(pd.DataFrame([{"キー": k, "メモ": v} for k, v in sorted(motor_memos.items())]), hide_index=True, use_container_width=True)

# --- タブ5: 公式リンク（出走表/直前情報は公式固定・前検はトップ+検索） ---
with tab_links:
    JST = timezone(timedelta(hours=9))
    today_hd = datetime.now(JST).strftime("%Y%m%d")

    cur_info = VENUE_LINKS[venue]
    cur_code = cur_info["code"]
    r_num = int(race_no.replace("R", ""))

    official_list = f"https://www.boatrace.jp/owpc/pc/race/racelist?rno={r_num}&jcd={cur_code}&hd={today_hd}"
    official_before = f"https://www.boatrace.jp/owpc/pc/race/beforeinfo?rno={r_num}&jcd={cur_code}&hd={today_hd}"
    official_index = "https://www.boatrace.jp/owpc/pc/race/index"
    search_motor = f"https://www.google.com/search?q={venue}+モーター+前検タイム"

    st.markdown(f"#### 🚤 選択中の開催場：{cur_code} {venue}（{race_no} / {today_hd}）")
    b1, b2, b3, b4 = st.columns(4)
    b1.link_button("📋 公式 出走表", official_list, use_container_width=True, type="primary")
    b2.link_button("⏱ 公式 直前情報", official_before, use_container_width=True, type="primary")
    b3.link_button("🔍 前検・モーター検索", search_motor, use_container_width=True)
    b4.link_button("🏠 場 公式HPトップ", cur_info["top"], use_container_width=True)

    st.caption("※非開催日や展示前で『不正なURL』が出た場合は、下の『本日の開催一覧』から開いてください。")
    st.link_button("📅 BOAT RACE公式 本日の開催一覧", official_index, use_container_width=False)

    st.divider()
    st.markdown("#### 🗺 全24場 公式リンク一覧")
    for v_name in VENUES_24:
        info = VENUE_LINKS[v_name]
        jcd = info["code"]
        l_url = f"https://www.boatrace.jp/owpc/pc/race/racelist?rno=1&jcd={jcd}&hd={today_hd}"
        b_url = f"https://www.boatrace.jp/owpc/pc/race/beforeinfo?rno=1&jcd={jcd}&hd={today_hd}"
        s_url = f"https://www.google.com/search?q={v_name}+モーター+前検タイム"
        st.markdown(
            f"<div class='link-card'>"
            f"<div class='link-title'>{jcd} {v_name}</div>"
            f"<div>"
            f"<a class='link-btn link-choku' href='{l_url}' target='_blank' rel='noopener noreferrer'>出走表</a>"
            f"<a class='link-btn link-choku' href='{b_url}' target='_blank' rel='noopener noreferrer'>直前情報</a>"
            f"<a class='link-btn link-motor' href='{s_url}' target='_blank' rel='noopener noreferrer'>前検検索</a>"
            f"<a class='link-btn link-top' href='{info['top']}' target='_blank' rel='noopener noreferrer'>公式HP</a>"
            f"</div>"
            f"</div>",
            unsafe_allow_html=True,
        )
