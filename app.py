import base64
import csv
import io
import json
import os
import re
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from itertools import permutations
from pathlib import Path
from typing import Any, Dict, List, Tuple

import streamlit as st
from PIL import Image

# ==========================================
# 基本設定・定数
# ==========================================
APP_NAME = "煩悩の相棒ぼーちゃん"
JST = timezone(timedelta(hours=9))
STORE_PATH = Path(__file__).resolve().parent / ".boachan_store.json"
MAX_RACE_OCR_FILES = 6

WEIGHT_BASELINE = {
    "M": 52.0,  # 男子基準
    "F": 48.0,  # 女子平均目安
}

FRAME_COLORS = {
    1: {"bg": "#F8FAFC", "fg": "#0F172A", "border": "#94A3B8", "name": "白"},
    2: {"bg": "#0F172A", "fg": "#F8FAFC", "border": "#334155", "name": "黒"},
    3: {"bg": "#EF4444", "fg": "#FFFFFF", "border": "#DC2626", "name": "赤"},
    4: {"bg": "#0284C7", "fg": "#FFFFFF", "border": "#0369A1", "name": "青"},
    5: {"bg": "#FACC15", "fg": "#0F172A", "border": "#CA8A04", "name": "黄"},
    6: {"bg": "#10B981", "fg": "#FFFFFF", "border": "#059669", "name": "緑"},
}

VENUE_LINKS = {
    "桐生": {"code": "01", "hp": "https://www.kiryu-kyotei.com/"},
    "戸田": {"code": "02", "hp": "https://www.boatrace-toda.jp/"},
    "江戸川": {"code": "03", "hp": "https://www.boatrace-edogawa.com/"},
    "平和島": {"code": "04", "hp": "https://www.heiwajima.gr.jp/"},
    "多摩川": {"code": "05", "hp": "https://www.boatrace-tamagawa.com/"},
    "浜名湖": {"code": "06", "hp": "https://www.boatrace-hamanako.jp/"},
    "蒲郡": {"code": "07", "hp": "https://www.gamagori-kyotei.com/"},
    "常滑": {"code": "08", "hp": "https://www.boatrace-tokoname.jp/"},
    "津": {"code": "09", "hp": "https://www.boatrace-tsu.jp/"},
    "三国": {"code": "10", "hp": "https://www.boatrace-mikuni.jp/"},
    "びわこ": {"code": "11", "hp": "https://www.boatrace-biwako.jp/"},
    "住之江": {"code": "12", "hp": "https://www.boatrace-suminoe.jp/"},
    "尼崎": {"code": "13", "hp": "https://www.boatrace-amagasaki.jp/"},
    "鳴門": {"code": "14", "hp": "https://www.n14.jp/"},
    "丸亀": {"code": "15", "hp": "https://www.marugameboat.jp/"},
    "児島": {"code": "16", "hp": "https://www.kojimaboat.jp/"},
    "宮島": {"code": "17", "hp": "https://www.boatrace-miyajima.com/"},
    "徳山": {"code": "18", "hp": "https://www.boatrace-tokuyama.jp/"},
    "下関": {"code": "19", "hp": "https://www.boatrace-shimonoseki.jp/"},
    "若松": {"code": "20", "hp": "https://www.wakyama.jp/"},
    "芦屋": {"code": "21", "hp": "https://www.boatrace-ashiya.com/"},
    "福岡": {"code": "22", "hp": "https://www.boatrace-fukuoka.com/"},
    "唐津": {"code": "23", "hp": "https://www.boatrace-karatsu.jp/"},
    "大村": {"code": "24", "hp": "https://omurakyotei.jp/"},
}

DEFAULT_BOATS = [
    {
        "frame": i,
        "name": f"{i}号艇選手",
        "gender": "M",
        "grade": "B1",
        "win_rate": 5.00,
        "motor_no": "",
        "motor_rate": 30.0,
        "weight": 52.0,
        "ex_time": 6.80,
        "tilt": -0.5,
        "course": i,
        "ex_st": 0.15,
        "mawari_ashi": None,
        "chokusen": None,
        "memo": "",
    }
    for i in range(1, 7)
]


def today_ymd() -> str:
    return datetime.now(JST).strftime("%Y%m%d")


def now_str() -> str:
    return datetime.now(JST).strftime("%Y-%m-%d %H:%M:%S")


def normalize_deadline(raw: Any) -> str:
    s = (
        str(raw or "")
        .strip()
        .translate(str.maketrans("：０１２３４５６７８９", ":0123456789"))
    )
    m = re.search(r"\b([01]?\d|2[0-3]):([0-5]\d)\b", s)
    if not m:
        return ""
    return f"{int(m.group(1)):02d}:{int(m.group(2)):02d}"


def get_official_urls(venue: str, race_no: int, ymd: str) -> Dict[str, str]:
    info = VENUE_LINKS.get(venue, VENUE_LINKS["大村"])
    code = info["code"]
    place_int = int(code)
    return {
        "official_racelist": (
            "https://www.boatrace.jp/owpc/pc/race/racelist"
            f"?rno={race_no}&jcd={code}&hd={ymd}"
        ),
        "official_before": (
            "https://www.boatrace.jp/owpc/pc/race/beforeinfo"
            f"?rno={race_no}&jcd={code}&hd={ymd}"
        ),
        "biyori_shusso": (
            "https://kyoteibiyori.com/race_shusso.php"
            f"?place_no={place_int}&race_no={race_no}&hiduke={ymd}"
        ),
        "biyori_tenkai": (
            "https://kyoteibiyori.com/race_tenkai.php"
            f"?place_no={place_int}&race_no={race_no}&hiduke={ymd}"
        ),
        "biyori_top": "https://kyoteibiyori.com/",
        "venue_hp": info["hp"],
    }


# ==========================================
# 永続化ストレージ（app.py 基準の固定パス）
# ==========================================
def load_store() -> Dict[str, Any]:
    if STORE_PATH.exists():
        try:
            data = json.loads(STORE_PATH.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                data.setdefault("motors", {})
                data.setdefault("race_logs", [])
                return data
        except Exception:
            pass
    return {"motors": {}, "race_logs": []}


def save_store(store: Dict[str, Any]) -> None:
    try:
        STORE_PATH.write_text(
            json.dumps(store, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    except Exception as e:
        st.error(f"保存に失敗しました: {e}")


# ==========================================
# ページ設定 & マリンブルー系 CSS
# ==========================================
st.set_page_config(
    page_title=APP_NAME,
    page_icon="🚤",
    layout="wide",
    initial_sidebar_state="collapsed",
)

MARINE_CSS = """
<style>
:root {
    color-scheme: light;
}
.stApp {
    background: linear-gradient(160deg, #E0F2FE 0%, #ECFEFF 52%, #F0FDFA 100%);
    color: #0F172A;
}
header[data-testid="stHeader"] {
    background: rgba(224, 242, 254, 0.85);
    backdrop-filter: blur(8px);
}
.hero-box {
    background: linear-gradient(135deg, #0284C7 0%, #0D9488 100%);
    border: 1px solid #38BDF8;
    border-radius: 16px;
    padding: 13px 16px;
    margin-bottom: 10px;
    box-shadow: 0 6px 18px rgba(2, 132, 199, 0.22);
}
.hero-title {
    font-size: 1.5rem;
    font-weight: 900;
    letter-spacing: 0.03em;
    color: #FFFFFF;
    margin: 0;
}
.hero-sub {
    color: #E0F2FE;
    font-size: 0.82rem;
    margin-top: 2px;
}
.marine-card {
    background: #FFFFFF;
    border: 1.5px solid #BAE6FD;
    border-radius: 14px;
    padding: 12px 14px;
    margin-bottom: 10px;
    box-shadow: 0 3px 10px rgba(2, 132, 199, 0.08);
    color: #0F172A;
}
a.biyori-btn {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    gap: 6px;
    width: 100%;
    padding: 11px 14px;
    border-radius: 12px;
    background: linear-gradient(90deg, #0369A1, #0F766E);
    color: #FFFFFF !important;
    font-weight: 900;
    text-decoration: none;
    border: 1px solid #0284C7;
    box-shadow: 0 4px 12px rgba(3, 105, 161, 0.25);
    font-size: 0.96rem;
    margin: 4px 0 8px 0;
}
.bet-grid {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    margin: 6px 0 12px 0;
}
.chip-main {
    background: #E0F2FE;
    border: 2px solid #0284C7;
    border-radius: 10px;
    padding: 8px 12px;
    min-width: 102px;
    text-align: center;
}
.chip-ana-honmei {
    background: #FFEDD5;
    border: 2px solid #EA580C;
    border-radius: 10px;
    padding: 8px 12px;
    min-width: 102px;
    text-align: center;
}
.chip-ana-osae {
    background: #FEF9C3;
    border: 1.5px solid #CA8A04;
    border-radius: 10px;
    padding: 7px 11px;
    min-width: 96px;
    text-align: center;
}
.chip-bonno {
    background: #F3E8FF;
    border: 1.5px dashed #7E22CE;
    border-radius: 10px;
    padding: 6px 10px;
    min-width: 92px;
    text-align: center;
}
.bet-code {
    font-size: 1.06rem;
    font-weight: 900;
    color: #0F172A;
}
.bet-meta {
    font-size: 0.74rem;
    font-weight: 700;
    color: #334155;
    margin-top: 2px;
}
.badge-weight-heavy {
    display: inline-block;
    background: #DC2626;
    color: #FFFFFF;
    font-size: 0.72rem;
    font-weight: 800;
    padding: 2px 6px;
    border-radius: 6px;
    margin-left: 4px;
}
.badge-weight-warn {
    display: inline-block;
    background: #D97706;
    color: #FFFFFF;
    font-size: 0.72rem;
    font-weight: 800;
    padding: 2px 6px;
    border-radius: 6px;
    margin-left: 4px;
}
.badge-gender-f {
    display: inline-block;
    background: #FCE7F3;
    border: 1px solid #DB2777;
    color: #9D174D;
    font-size: 0.72rem;
    font-weight: 800;
    padding: 1px 6px;
    border-radius: 6px;
    margin-left: 4px;
}
.badge-frame {
    display: inline-block;
    width: 24px;
    height: 24px;
    line-height: 24px;
    text-align: center;
    border-radius: 6px;
    font-weight: 900;
    font-size: 0.85rem;
}
.form-pill {
    display: inline-block;
    background: #FFFFFF;
    border: 1.5px solid #0284C7;
    border-radius: 8px;
    padding: 5px 11px;
    font-size: 0.88rem;
    font-weight: 800;
    color: #0C4A6E;
    margin: 4px 0 8px 0;
}
.course-seq-box {
    display: inline-flex;
    align-items: center;
    gap: 4px;
    background: #F0F9FF;
    border: 1.5px solid #0284C7;
    border-radius: 10px;
    padding: 6px 12px;
    font-weight: 900;
    color: #0C4A6E;
    margin: 4px 0 8px 0;
}

/* 入力欄・アップローダー・ボタンの視認性 */
[data-baseweb="base-input"],
[data-baseweb="input"],
div[data-baseweb="input"] > div,
div[data-baseweb="input"] input,
textarea {
    background-color: #FFFFFF !important;
    color: #0F172A !important;
    border-color: #7DD3FC !important;
}
[data-testid="stFileUploaderDropzone"],
[data-testid="stFileUploaderFile"],
[data-testid="stFileUploader"] section {
    background-color: #FFFFFF !important;
    color: #0F172A !important;
    border-color: #0284C7 !important;
}
[data-testid="stLinkButton"] > a,
[data-testid="stLinkButton"] button {
    background-color: #FFFFFF !important;
    color: #0C4A6E !important;
    border: 1.5px solid #0284C7 !important;
    font-weight: 800 !important;
}
[data-testid="stLinkButton"] > a:hover {
    background-color: #E0F2FE !important;
}
button[kind="secondary"] {
    background-color: #FFFFFF !important;
    color: #0F172A !important;
    border: 1.5px solid #7DD3FC !important;
    font-weight: 800 !important;
}
button[kind="secondary"]:hover {
    background-color: #E0F2FE !important;
    border-color: #0284C7 !important;
}
button[kind="primary"] {
    background: linear-gradient(90deg, #0284C7, #0D9488) !important;
    border: 1.5px solid #0369A1 !important;
    color: #FFFFFF !important;
    font-weight: 900 !important;
}
button[data-baseweb="tab"] {
    color: #334155 !important;
    font-weight: 800 !important;
}
button[data-baseweb="tab"][aria-selected="true"] {
    color: #0369A1 !important;
    border-bottom-color: #0284C7 !important;
}

/* アラート（赤・黄・緑・青）のコントラスト固定 */
[data-testid="stAlert"] {
    border-radius: 12px !important;
    border-width: 1.5px !important;
}
[data-testid="stAlert"] [data-testid="stMarkdownContainer"] p,
[data-testid="stAlert"] [data-testid="stMarkdownContainer"] code {
    color: #0F172A !important;
    font-weight: 700 !important;
}
</style>
"""
st.markdown(MARINE_CSS, unsafe_allow_html=True)


# ==========================================
# Session State 初期化（開催場変更でも固定！）
# ==========================================
def init_state() -> None:
    if "store" not in st.session_state:
        st.session_state.store = load_store()
    if "venue" not in st.session_state:
        st.session_state.venue = "大村"
    if "venue_picker_open" not in st.session_state:
        st.session_state.venue_picker_open = False
    if "race_no" not in st.session_state:
        st.session_state.race_no = 1
    if "deadline" not in st.session_state:
        st.session_state.deadline = ""
    if "boats" not in st.session_state:
        st.session_state.boats = [dict(b) for b in DEFAULT_BOATS]
    if "course_order" not in st.session_state:
        st.session_state.course_order = [1, 2, 3, 4, 5, 6]
    if "weather" not in st.session_state:
        st.session_state.weather = {
            "wind_dir": "無風",
            "wind_speed": 0.0,
            "wave": 0.0,
            "stabilizer": False,
            "ex_course_change": False,
            "memo": "",
        }
    if "odds" not in st.session_state:
        st.session_state.odds = {}
    if "main_points" not in st.session_state:
        st.session_state.main_points = 4
    if "pending_race_ocr" not in st.session_state:
        st.session_state.pending_race_ocr = None
    if "pending_odds_ocr" not in st.session_state:
        st.session_state.pending_odds_ocr = None
    if "pending_motors_ocr" not in st.session_state:
        st.session_state.pending_motors_ocr = None
    if "pending_result_ocr" not in st.session_state:
        st.session_state.pending_result_ocr = None


def apply_course_order_to_boats(order: List[int]) -> None:
    """order[course_idx - 1] = frame の順列から、各艇の course を更新"""
    valid: List[int] = []
    for x in order:
        try:
            xi = int(x)
        except Exception:
            continue
        if 1 <= xi <= 6 and xi not in valid:
            valid.append(xi)
    for xi in range(1, 7):
        if xi not in valid:
            valid.append(xi)
    st.session_state.course_order = valid
    course_map = {frame: idx + 1 for idx, frame in enumerate(valid)}
    for b in st.session_state.boats:
        f = int(b["frame"])
        b["course"] = course_map.get(f, f)


def reset_current_race() -> None:
    st.session_state.deadline = ""
    st.session_state.boats = [dict(b) for b in DEFAULT_BOATS]
    st.session_state.course_order = [1, 2, 3, 4, 5, 6]
    st.session_state.weather = {
        "wind_dir": "無風",
        "wind_speed": 0.0,
        "wave": 0.0,
        "stabilizer": False,
        "ex_course_change": False,
        "memo": "",
    }
    st.session_state.odds = {}
    st.session_state.pending_race_ocr = None
    st.session_state.pending_odds_ocr = None
    st.session_state.pending_motors_ocr = None
    st.session_state.pending_result_ocr = None


init_state()

# ==========================================
# pending_* 反映（Streamlit widget 生成前）
# ==========================================
if st.session_state.pending_race_ocr:
    payload = st.session_state.pending_race_ocr
    if isinstance(payload, dict):
        if payload.get("venue") in VENUE_LINKS:
            st.session_state.venue = payload["venue"]
        if isinstance(payload.get("race_no"), int) and 1 <= payload["race_no"] <= 12:
            st.session_state.race_no = payload["race_no"]
        dl = normalize_deadline(payload.get("deadline"))
        if dl:
            st.session_state.deadline = dl
        if isinstance(payload.get("weather"), dict):
            w_in = payload["weather"]
            for wk in ("wind_dir", "wind_speed", "wave", "memo"):
                if w_in.get(wk) not in (None, ""):
                    st.session_state.weather[wk] = w_in[wk]
            if isinstance(w_in.get("stabilizer"), bool):
                st.session_state.weather["stabilizer"] = w_in["stabilizer"]
            if isinstance(w_in.get("ex_course_change"), bool):
                st.session_state.weather["ex_course_change"] = w_in["ex_course_change"]

        venue_motors = st.session_state.store.setdefault("motors", {}).setdefault(
            st.session_state.venue, {}
        )
        motor_saved_count = 0

        ocr_boats = payload.get("boats", [])
        course_pairs: List[Tuple[int, int]] = []
        if isinstance(ocr_boats, list):
            for ob in ocr_boats:
                if not isinstance(ob, dict):
                    continue
                try:
                    f = int(ob.get("frame", 0))
                except Exception:
                    continue
                if 1 <= f <= 6:
                    target = st.session_state.boats[f - 1]
                    g = str(ob.get("gender", "")).upper()
                    if g in ("M", "F"):
                        target["gender"] = g
                    for k in (
                        "name",
                        "grade",
                        "win_rate",
                        "motor_no",
                        "motor_rate",
                        "weight",
                        "ex_time",
                        "tilt",
                        "course",
                        "ex_st",
                        "mawari_ashi",
                        "chokusen",
                    ):
                        if ob.get(k) not in (None, ""):
                            target[k] = ob[k]

                    try:
                        c_val = int(target.get("course", f))
                        if 1 <= c_val <= 6:
                            course_pairs.append((c_val, f))
                    except Exception:
                        pass

                    mno = str(target.get("motor_no", "")).strip()
                    mrate_raw = target.get("motor_rate")
                    if mno and mrate_raw not in (None, ""):
                        try:
                            venue_motors[mno] = {
                                "rate": float(mrate_raw),
                                "memo": venue_motors.get(mno, {}).get("memo", "OCR取込"),
                            }
                            motor_saved_count += 1
                        except Exception:
                            pass

        raw_order = payload.get("course_order")
        applied_order = False
        if isinstance(raw_order, list) and len(raw_order) == 6:
            try:
                parsed_order = [int(x) for x in raw_order]
                if set(parsed_order) == {1, 2, 3, 4, 5, 6}:
                    apply_course_order_to_boats(parsed_order)
                    applied_order = True
            except Exception:
                pass

        if not applied_order and len(course_pairs) == 6:
            ordered_frames = [f for _, f in sorted(course_pairs, key=lambda x: x[0])]
            if len(set(ordered_frames)) == 6:
                apply_course_order_to_boats(ordered_frames)

        if motor_saved_count > 0:
            save_store(st.session_state.store)

    st.session_state.pending_race_ocr = None
    st.toast("✅ 最大6枚OCR（出走・直前・展示・モータ）を反映しました", icon="🚤")

if st.session_state.pending_odds_ocr:
    po = st.session_state.pending_odds_ocr
    if isinstance(po, dict):
        st.session_state.odds.update(po)
    st.session_state.pending_odds_ocr = None
    st.toast("✅ オッズOCRを反映しました", icon="💴")

if st.session_state.pending_motors_ocr:
    pm = st.session_state.pending_motors_ocr
    if isinstance(pm, dict) and pm:
        venue_map = st.session_state.store.setdefault("motors", {}).setdefault(
            st.session_state.venue, {}
        )
        for mno, mdata in pm.items():
            venue_map[mno] = mdata
        save_store(st.session_state.store)
        st.toast(f"✅ モーター {len(pm)}件をOCR保存しました", icon="⚙")
    st.session_state.pending_motors_ocr = None


# ==========================================
# Gemini OCR ヘルパー（REST v1beta ＋ 最新3.x Flash最優先）
# ==========================================
def get_gemini_api_key() -> str:
    key = os.getenv("GEMINI_API_KEY", "")
    if not key:
        try:
            key = st.secrets.get("GEMINI_API_KEY", "")
        except Exception:
            key = ""
    return key


def parse_json_safe(text: str) -> Any:
    text = (text or "").strip()
    m = re.search(r"```(?:json)?\s*([\s\S]*?)```", text)
    if m:
        text = m.group(1).strip()
    try:
        return json.loads(text)
    except Exception:
        s_obj, e_obj = text.find("{"), text.rfind("}")
        s_arr, e_arr = text.find("["), text.rfind("]")
        if s_obj != -1 and e_obj > s_obj:
            try:
                return json.loads(text[s_obj : e_obj + 1])
            except Exception:
                pass
        if s_arr != -1 and e_arr > s_arr:
            try:
                return json.loads(text[s_arr : e_arr + 1])
            except Exception:
                pass
    return None


def _pil_to_inline_part(img: Image.Image) -> Dict[str, Any]:
    buf = io.BytesIO()
    rgb = img.convert("RGB")
    rgb.save(buf, format="JPEG", quality=85)
    return {
        "inline_data": {
            "mime_type": "image/jpeg",
            "data": base64.b64encode(buf.getvalue()).decode("ascii"),
        }
    }


def _http_json(url: str, payload: Dict[str, Any] | None = None) -> Dict[str, Any]:
    data = None
    headers = {"Content-Type": "application/json"}
    method = "GET"
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        method = "POST"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=60) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _list_available_models(api_key: str) -> List[str]:
    url = f"https://generativelanguage.googleapis.com/v1beta/models?key={api_key}"
    try:
        res = _http_json(url)
        names: List[str] = []
        for m in res.get("models", []):
            methods = m.get("supportedGenerationMethods", []) or []
            if "generateContent" not in methods:
                continue
            name = str(m.get("name", "")).replace("models/", "")
            if "gemini" not in name:
                continue
            if any(
                bad in name
                for bad in ("embedding", "image", "tts", "audio", "robotics", "veo")
            ):
                continue
            names.append(name)
        names.sort(
            key=lambda n: (
                0
                if "3.5-flash-lite" in n
                else (
                    1
                    if "3.8-flash" in n
                    else (2 if "flash-lite" in n else (3 if "flash" in n else 4))
                ),
                n,
            )
        )
        return names
    except Exception:
        return []


def call_gemini_ocr(images: List[Image.Image], prompt: str) -> Any:
    api_key = get_gemini_api_key()
    if not api_key:
        st.error(
            "GEMINI_API_KEY が未設定です（環境変数または Streamlit Secrets"
            " に設定してください）。"
        )
        return None

    parts: List[Dict[str, Any]] = [{"text": prompt}]
    for img in images:
        parts.append(_pil_to_inline_part(img))
    payload = {"contents": [{"parts": parts}]}

    discovered = _list_available_models(api_key)
    candidates: List[str] = []
    for n in [
        "gemini-3.5-flash-lite",
        "gemini-3.8-flash",
        *discovered,
    ]:
        if n and n not in candidates:
            candidates.append(n)

    errors: List[str] = []
    for model_name in candidates:
        url = (
            "https://generativelanguage.googleapis.com/v1beta/models/"
            f"{model_name}:generateContent?key={api_key}"
        )
        try:
            res = _http_json(url, payload)
            cand = (res.get("candidates") or [{}])[0]
            content_parts = (cand.get("content") or {}).get("parts") or []
            text = "\n".join(
                str(p.get("text", "")) for p in content_parts if "text" in p
            )
            return parse_json_safe(text)
        except urllib.error.HTTPError as e:
            body = ""
            try:
                body = e.read().decode("utf-8", errors="replace")[:300]
            except Exception:
                pass
            errors.append(f"{model_name}: HTTP {e.code} {body}")
            if e.code in (404, 429):
                continue
            break
        except Exception as e:
            errors.append(f"{model_name}: {type(e).__name__}: {e}")
            break

    st.error("Gemini OCR に失敗しました:\n" + "\n".join(errors[:5]))
    return None


def normalize_odds_payload(data: Any) -> Dict[str, float]:
    out: Dict[str, float] = {}
    if isinstance(data, dict):
        if "odds" in data and isinstance(data["odds"], (dict, list)):
            return normalize_odds_payload(data["odds"])
        for k, v in data.items():
            code = str(k).strip().replace("–", "-").replace("—", "-")
            if re.fullmatch(r"[1-6]-[1-6]-[1-6]", code):
                try:
                    val = float(str(v).replace(",", ""))
                    if val > 0:
                        out[code] = val
                except Exception:
                    pass
    elif isinstance(data, list):
        for item in data:
            if not isinstance(item, dict):
                continue
            code = str(item.get("combo") or item.get("bet") or item.get("code") or "")
            code = code.strip().replace("–", "-").replace("—", "-")
            if not code and all(k in item for k in ("first", "second", "third")):
                code = f"{item['first']}-{item['second']}-{item['third']}"
            if re.fullmatch(r"[1-6]-[1-6]-[1-6]", code):
                try:
                    val = float(str(item.get("odds", 0)).replace(",", ""))
                    if val > 0:
                        out[code] = val
                except Exception:
                    pass
    return out


def normalize_motors_payload(data: Any) -> Dict[str, Dict[str, Any]]:
    out: Dict[str, Dict[str, Any]] = {}
    if isinstance(data, dict):
        if "motors" in data and isinstance(data["motors"], (dict, list)):
            return normalize_motors_payload(data["motors"])
        for k, v in data.items():
            no = str(k).strip().lstrip("#＃")
            if not no:
                continue
            if isinstance(v, dict):
                try:
                    rate = float(str(v.get("rate", 30.0)).replace("%", ""))
                except Exception:
                    rate = 30.0
                memo = str(v.get("memo", "画像OCR")).strip()
                out[no] = {"rate": rate, "memo": memo}
            else:
                try:
                    rate = float(str(v).replace("%", ""))
                    out[no] = {"rate": rate, "memo": "画像OCR"}
                except Exception:
                    pass
    elif isinstance(data, list):
        for item in data:
            if not isinstance(item, dict):
                continue
            no = (
                str(item.get("motor_no") or item.get("no") or item.get("motor") or "")
                .strip()
                .lstrip("#＃")
            )
            if not no:
                continue
            try:
                rate = float(
                    str(
                        item.get("motor_rate")
                        or item.get("rate")
                        or item.get("two_rate")
                        or 30.0
                    ).replace("%", "")
                )
            except Exception:
                rate = 30.0
            memo = str(item.get("memo") or item.get("rank") or "画像OCR").strip()
            out[no] = {"rate": rate, "memo": memo}
    return out


# ==========================================
# スコア計算・男女別体重基準ペナルティ・買い目生成
# ==========================================
def calc_weight_penalty(
    weight: float, gender: str = "M"
) -> Tuple[float, str, float]:
    g = "F" if str(gender).upper() == "F" else "M"
    base = WEIGHT_BASELINE[g]
    diff = float(weight) - base
    heavy_th = 55.0 if g == "F" else 60.0
    warn_th = 52.0 if g == "F" else 57.0

    if diff <= 0:
        pen = min(1.5, abs(diff) * 0.15)
        return pen, "", base
    if float(weight) >= heavy_th:
        return -(diff * 0.55 + 2.5), "HEAVY", base
    if float(weight) >= warn_th:
        return -(diff * 0.38), "WARN", base
    return -(diff * 0.22), "", base


def score_boats(
    boats: List[Dict[str, Any]], venue: str, motors_map: Dict[str, Any]
) -> List[Dict[str, Any]]:
    scored = []
    ex_times = [float(b.get("ex_time", 6.80) or 6.80) for b in boats]
    min_ex = min(ex_times) if ex_times else 6.80

    for b in boats:
        frame = int(b["frame"])
        gender = "F" if str(b.get("gender", "M")).upper() == "F" else "M"
        win_rate = float(b.get("win_rate", 5.0) or 5.0)
        motor_no = str(b.get("motor_no", "")).strip()
        motor_rate = float(b.get("motor_rate", 30.0) or 30.0)

        if motor_no and motor_no in motors_map:
            saved_m = motors_map[motor_no]
            if isinstance(saved_m, dict) and saved_m.get("rate") is not None:
                motor_rate = float(saved_m["rate"])

        weight = float(
            b.get("weight", WEIGHT_BASELINE[gender]) or WEIGHT_BASELINE[gender]
        )
        ex_time = float(b.get("ex_time", 6.80) or 6.80)
        course = int(b.get("course", frame) or frame)
        ex_st = float(b.get("ex_st", 0.15) or 0.15)

        base_in = 8.5 if venue == "大村" else 6.5
        course_bonus = {
            1: base_in,
            2: 3.4,
            3: 2.5,
            4: 1.7,
            5: 0.8,
            6: 0.2,
        }.get(course, 0.0)
        ex_bonus = max(0.0, (0.25 - (ex_time - min_ex)) * 18.0)
        st_bonus = max(0.0, (0.25 - max(0.0, ex_st)) * 12.0)

        mawari_bonus = 0.0
        if b.get("mawari_ashi") not in (None, ""):
            try:
                mawari_bonus = (float(b["mawari_ashi"]) - 6.60) * 1.4
            except Exception:
                mawari_bonus = 0.0
        chokusen_bonus = 0.0
        if b.get("chokusen") not in (None, ""):
            try:
                chokusen_bonus = (float(b["chokusen"]) - 7.25) * 1.4
            except Exception:
                chokusen_bonus = 0.0

        w_pen, w_badge, w_base = calc_weight_penalty(weight, gender)

        total = (
            win_rate * 2.1
            + motor_rate * 0.14
            + course_bonus
            + ex_bonus
            + st_bonus
            + mawari_bonus
            + chokusen_bonus
            + w_pen
        )
        row = dict(b)
        row.update({
            "gender": gender,
            "course": course,
            "motor_rate_eff": motor_rate,
            "w_pen": round(w_pen, 2),
            "w_badge": w_badge,
            "w_base": w_base,
            "score": round(total, 2),
        })
        scored.append(row)
    return scored


def build_predictions(
    scored: List[Dict[str, Any]], odds: Dict[str, float], main_points: int
) -> Dict[str, List[Dict[str, Any]]]:
    score_map = {int(b["frame"]): float(b["score"]) for b in scored}
    course_map = {int(b["frame"]): int(b["course"]) for b in scored}
    ranked_frames = [
        int(b["frame"]) for b in sorted(scored, key=lambda x: x["score"], reverse=True)
    ]
    top3_set = set(ranked_frames[:3])
    top4_set = set(ranked_frames[:4])

    max_s = max(score_map.values()) if score_map else 1.0
    min_s = min(score_map.values()) if score_map else 0.0
    span = max(0.5, max_s - min_s)

    combos = []
    for a, b, c in permutations([1, 2, 3, 4, 5, 6], 3):
        code = f"{a}-{b}-{c}"
        raw_score = score_map[a] * 1.45 + score_map[b] * 1.05 + score_map[c] * 0.65
        norm = ((raw_score - (min_s * 3.15)) / (span * 3.15)) * 100.0
        norm = max(0.0, min(100.0, norm))
        o = odds.get(code)
        if o and o > 0:
            ana_score = (norm * 0.62) + min(40.0, (o**0.55) * 4.5)
        else:
            # 穴は「1着が本命軸以外（特に2〜4コース攻め）」かつ「上位艇が絡む現実的な組み合わせ」を優先
            is_outer_头 = 0 if course_map.get(a, a) == 1 else 1.0
            in_top4_cnt = sum(1 for x in (a, b, c) if x in top4_set)
            ana_score = (
                norm * 0.65
                + (18.0 if is_outer_头 else 0.0)
                + in_top4_cnt * 6.5
            )

        combos.append({
            "code": code,
            "a": a,
            "b": b,
            "c": c,
            "score": round(raw_score, 2),
            "norm": round(norm, 1),
            "odds": o,
            "ana_score": round(ana_score, 2),
        })

    by_main = sorted(combos, key=lambda x: x["score"], reverse=True)
    main_points = max(4, min(8, int(main_points)))
    main_bets = by_main[:main_points]
    main_codes = {x["code"] for x in main_bets}

    # 穴の本命（6点）：上位4艇以内で構成された波乱目
    ana_pool = [
        x
        for x in combos
        if x["code"] not in main_codes
        and {x["a"], x["b"], x["c"]}.issubset(top4_set)
    ]
    if len(ana_pool) < 6:
        extra = [x for x in combos if x["code"] not in main_codes and x not in ana_pool]
        ana_pool.extend(sorted(extra, key=lambda x: x["ana_score"], reverse=True))
    ana_honmei = sorted(ana_pool, key=lambda x: x["ana_score"], reverse=True)[:6]
    ah_codes = {x["code"] for x in ana_honmei}

    # 抑え（8点）：本命・穴の本命のヒモ抜け・折り返しケア
    osae_pool = [
        x
        for x in combos
        if x["code"] not in main_codes
        and x["code"] not in ah_codes
        and len({x["a"], x["b"], x["c"]} & top3_set) >= 2
    ]
    ana_osae = sorted(osae_pool, key=lambda x: x["score"], reverse=True)[:8]
    ao_codes = {x["code"] for x in ana_osae}

    # 煩悩目（最大12点まで）：遊び枠として厳選
    bonno_pool = [
        x
        for x in combos
        if x["code"] not in main_codes
        and x["code"] not in ah_codes
        and x["code"] not in ao_codes
    ]
    bonno_bets = sorted(bonno_pool, key=lambda x: x["ana_score"], reverse=True)[:12]

    return {
        "main": main_bets,
        "ana_honmei": ana_honmei,
        "ana_osae": ana_osae,
        "bonno": bonno_bets,
    }


def format_formation(bets: List[Dict[str, Any]]) -> str:
    if not bets:
        return "-"
    a = "".join(str(x) for x in sorted({b["a"] for b in bets}))
    b = "".join(str(x) for x in sorted({b["b"] for b in bets}))
    c = "".join(str(x) for x in sorted({b["c"] for b in bets}))
    return f"{a} - {b} - {c}"


# ==========================================
# SVG 舟のスタート展示図
# ==========================================
def render_slit_svg(boats: List[Dict[str, Any]]) -> str:
    sorted_boats = sorted(boats, key=lambda x: int(x.get("course", x["frame"])))
    rows = []
    y = 26
    for b in sorted_boats:
        f = int(b["frame"])
        c = int(b.get("course", f))
        st_val = float(b.get("ex_st", 0.15) or 0.15)
        fc = FRAME_COLORS[f]
        boat_x = max(25, min(265, 255 - int(max(0.0, st_val) * 520)))
        boat_svg = (
            f'<g transform="translate({boat_x},{y})">'
            f'<polygon points="0,4 38,0 56,10 38,20 0,16" fill="{fc["bg"]}"'
            f' stroke="{fc["border"]}" stroke-width="1.5"/>'
            f'<text x="20" y="14" font-size="11" font-weight="900"'
            f' fill="{fc["fg"]}" text-anchor="middle">{f}</text>'
            f"</g>"
        )
        rows.append(
            f'<text x="8" y="{y+14}" font-size="11" fill="#0369A1"'
            f' font-weight="800">{c}C</text>'
            f'<line x1="28" y1="{y+10}" x2="320" y2="{y+10}" stroke="#BAE6FD"'
            ' stroke-dasharray="3,4"/>'
            f"{boat_svg}"
            f'<text x="326" y="{y+14}" font-size="11" fill="#0F172A"'
            f' font-weight="800">.{int(round(st_val*100)):02d}</text>'
        )
        y += 30

    return (
        '<svg viewBox="0 0 365 215" style="width:100%;max-width:460px;'
        'background:#F0F9FF;border-radius:12px;'
        'border:1.5px solid #0284C7;display:block;margin:6px 0;">'
        '<line x1="312" y1="14" x2="312" y2="205" stroke="#DC2626"'
        ' stroke-width="3"/>'
        '<text x="312" y="12" font-size="9" fill="#DC2626" font-weight="900"'
        ' text-anchor="middle">START</text>'
        + "".join(rows)
        + "</svg>"
    )


# ==========================================
# ヘッダー（キーボードが出ないボタン式 開催場＆R選択）
# ==========================================
ymd_now = today_ymd()
order_str = "".join(str(x) for x in st.session_state.course_order)
st.markdown(
    f"""
    <div class="hero-box">
      <div class="hero-title">🚤 {APP_NAME}</div>
      <div class="hero-sub">マリン仕様 ／ {st.session_state.venue} {st.session_state.race_no}R ／ 進入: {order_str}（展示進入ベース）</div>
    </div>
    """,
    unsafe_allow_html=True,
)

top_c1, top_c2 = st.columns([2.3, 1.0])
with top_c1:
    arrow = "▲ 閉じる" if st.session_state.venue_picker_open else "▼ 変更"
    if st.button(
        f"🏟 開催場：{st.session_state.venue}（{arrow}）",
        key="toggle_venue_picker",
        use_container_width=True,
        type="primary",
    ):
        st.session_state.venue_picker_open = not st.session_state.venue_picker_open
        st.rerun()
with top_c2:
    if st.button("🔄 リセット", key="reset_btn", use_container_width=True):
        reset_current_race()
        st.toast("このレースの入力データをリセットしました", icon="🔄")
        st.rerun()

if st.session_state.venue_picker_open:
    st.markdown('<div class="marine-card">', unsafe_allow_html=True)
    st.caption("タップで即切替（開催場を変えても入力データは保持されます）")
    venue_list = list(VENUE_LINKS.keys())
    for row_start in range(0, len(venue_list), 4):
        v_cols = st.columns(4)
        for idx, v_name in enumerate(venue_list[row_start : row_start + 4]):
            is_cur = v_name == st.session_state.venue
            with v_cols[idx]:
                if st.button(
                    v_name,
                    key=f"v_pick_{v_name}",
                    use_container_width=True,
                    type="primary" if is_cur else "secondary",
                ):
                    st.session_state.venue = v_name
                    st.session_state.venue_picker_open = False
                    st.rerun()
    st.markdown("</div>", unsafe_allow_html=True)

st.caption("レース番号（1タップ切替）")
for r_start in (1, 7):
    r_cols = st.columns(6)
    for i in range(6):
        r_num = r_start + i
        is_r = r_num == int(st.session_state.race_no)
        with r_cols[i]:
            if st.button(
                f"{r_num}R",
                key=f"r_pick_{r_num}",
                use_container_width=True,
                type="primary" if is_r else "secondary",
            ):
                st.session_state.race_no = r_num
                st.rerun()

dl_input = st.text_input(
    "締切時刻 (HH:MM) ※OCR自動反映 or 手入力",
    value=st.session_state.deadline,
    placeholder="例: 18:34",
    key="deadline_input",
)
norm_dl = normalize_deadline(dl_input)
if dl_input.strip() == "" and st.session_state.deadline != "":
    st.session_state.deadline = ""
elif norm_dl and norm_dl != st.session_state.deadline:
    st.session_state.deadline = norm_dl

urls = get_official_urls(
    st.session_state.venue, st.session_state.race_no, ymd_now
)

st.markdown(
    f'<a class="biyori-btn" href="{urls["biyori_shusso"]}" target="_blank"'
    f' rel="noopener noreferrer">🌊 競艇日和（{st.session_state.venue}'
    f" {st.session_state.race_no}R）を開く</a>",
    unsafe_allow_html=True,
)

dl_display = st.session_state.deadline
if dl_display:
    timer_html = f"""
    <!DOCTYPE html>
    <html>
    <head>
      <meta charset="utf-8">
      <style>
        html, body {{
          margin: 0; padding: 0; background: transparent;
          font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
        }}
        .timer-bar {{
          display: flex; align-items: center; justify-content: space-between; gap: 10px;
          background: #FFFFFF; border: 1.5px solid #0284C7; border-radius: 12px;
          padding: 10px 14px; box-sizing: border-box;
        }}
        .timer-label {{ font-size: 0.88rem; color: #0F172A; font-weight: 700; min-width: 0; }}
        .timer-clock {{
          font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
          font-size: 1.25rem; font-weight: 900; color: #0369A1;
          white-space: nowrap; flex-shrink: 0;
        }}
        .timer-warn {{ color: #B45309 !important; }}
        .timer-danger {{ color: #DC2626 !important; }}
        .timer-expired {{ color: #64748B !important; }}
      </style>
    </head>
    <body>
      <div class="timer-bar">
        <div class="timer-label">⏳ 締切時刻 <b>{dl_display}</b>（JST）</div>
        <div id="clock" class="timer-clock">--:--</div>
      </div>
      <script>
        (function() {{
          const el = document.getElementById("clock");
          const parts = "{dl_display}".split(":");
          const targetH = parseInt(parts[0], 10);
          const targetM = parseInt(parts[1], 10);
          function getJstParts() {{
            const now = new Date();
            const fmt = new Intl.DateTimeFormat("en-GB", {{
              timeZone: "Asia/Tokyo", hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: false
            }});
            const map = {{}};
            for (const item of fmt.formatToParts(now)) {{
              if (item.type !== "literal") map[item.type] = parseInt(item.value, 10);
            }}
            return map;
          }}
          function tick() {{
            const j = getJstParts();
            const diff = (targetH * 3600 + targetM * 60) - (j.hour * 3600 + j.minute * 60 + j.second);
            el.classList.remove("timer-warn", "timer-danger", "timer-expired");
            if (diff <= 0) {{
              el.textContent = "締切終了"; el.classList.add("timer-expired"); return;
            }}
            const mins = Math.floor(diff / 60);
            const secs = diff % 60;
            el.textContent = "残り " + String(mins).padStart(2, "0") + ":" + String(secs).padStart(2, "0");
            if (diff <= 180) el.classList.add("timer-danger");
            else if (diff <= 300) el.classList.add("timer-warn");
          }}
          tick();
          setInterval(tick, 1000);
        }})();
      </script>
    </body>
    </html>
    """
else:
    timer_html = """
    <!DOCTYPE html>
    <html>
    <head>
      <meta charset="utf-8">
      <style>
        html, body { margin: 0; padding: 0; background: transparent; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; }
        .timer-bar {
          display: flex; align-items: center; justify-content: space-between; gap: 10px;
          background: #FFFFFF; border: 1.5px solid #7DD3FC; border-radius: 12px;
          padding: 10px 14px; box-sizing: border-box;
        }
        .timer-label { font-size: 0.85rem; color: #334155; font-weight: 700; min-width: 0; }
        .timer-clock {
          font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
          font-size: 1.25rem; font-weight: 900; color: #64748B; white-space: nowrap; flex-shrink: 0;
        }
      </style>
    </head>
    <body>
      <div class="timer-bar">
        <div class="timer-label">⏳ 締切タイマー未設定（OCR自動反映 または 上の HH:MM に入力）</div>
        <div class="timer-clock">--:--</div>
      </div>
    </body>
    </html>
    """
st.components.v1.html(timer_html, height=66)

motors_for_venue = st.session_state.store.get("motors", {}).get(
    st.session_state.venue, {}
)
scored_boats = score_boats(
    st.session_state.boats, st.session_state.venue, motors_for_venue
)
preds = build_predictions(
    scored_boats, st.session_state.odds, st.session_state.main_points
)

# ==========================================
# 6タブ構成
# ==========================================
tab1, tab2, tab3, tab4, tab5, tab6 = st.tabs([
    "🏆 予想・買い目",
    "📋 出走・直前",
    "⚙ モーター保持",
    "💴 オッズ入力",
    "📊 結果・振り返り",
    "🔗 公式リンク",
])

# ------------------------------------------
# Tab 1: 予想・買い目
# ------------------------------------------
with tab1:
    st.markdown("### 🧭 進入コース切替（押した順番で 1C→6C が決定）")
    st.caption("例: 1 → 3 → 2 → 4 → 6 → 5 の順で押すと「132465」進入になります。")
    order_cols = st.columns([1, 1, 1, 1, 1, 1, 1.3, 1.3])
    cur_order = list(st.session_state.course_order)
    for num in range(1, 7):
        pos = cur_order.index(num) + 1 if num in cur_order else num
        btn_label = f"{num} ({pos}C)"
        with order_cols[num - 1]:
            if st.button(
                btn_label,
                key=f"course_seq_btn_{num}",
                use_container_width=True,
                type="secondary",
            ):
                new_order = [num] + [x for x in cur_order if x != num]
                apply_course_order_to_boats(new_order)
                st.rerun()
    with order_cols[6]:
        if st.button("枠なり", key="course_wakunari_btn", use_container_width=True):
            apply_course_order_to_boats([1, 2, 3, 4, 5, 6])
            st.rerun()
    with order_cols[7]:
        if st.button("クリア", key="course_clear_btn", use_container_width=True):
            apply_course_order_to_boats([1, 2, 3, 4, 5, 6])
            st.rerun()

    seq_badges = " → ".join(
        f"{c}C:{f}号艇" for c, f in enumerate(st.session_state.course_order, start=1)
    )
    chg_txt = (
        " ／ 展示進入変化あり"
        if st.session_state.weather.get("ex_course_change")
        else ""
    )
    st.markdown(
        f'<div class="course-seq-box">現在進入：<b>{order_str}</b>'
        f' <span style="font-size:0.8rem;font-weight:700;">（{seq_badges}{chg_txt}）</span></div>',
        unsafe_allow_html=True,
    )

    c_pt, c_info = st.columns([1.6, 2.4])
    with c_pt:
        pts = st.radio(
            "本命目の点数",
            [4, 5, 6, 8],
            index=[4, 5, 6, 8].index(st.session_state.main_points)
            if st.session_state.main_points in [4, 5, 6, 8]
            else 0,
            horizontal=True,
        )
        if pts != st.session_state.main_points:
            st.session_state.main_points = pts
            st.rerun()
    with c_info:
        w = st.session_state.weather
        st.caption(
            f"風: {w['wind_dir']} {w['wind_speed']}m ／ 波: {w['wave']}cm ／"
            f" 安定板: {'あり' if w['stabilizer'] else 'なし'} ／ オッズ登録:"
            f" {len(st.session_state.odds)}点 ／ 体重基準: 男52.0kg・女48.0kg"
        )

    st.markdown(f"### 🎯 本命目（{len(preds['main'])}点）")
    st.markdown(
        f'<div class="form-pill">フォーメーション：{format_formation(preds["main"])}</div>',
        unsafe_allow_html=True,
    )
    main_html = '<div class="bet-grid">'
    for x in preds["main"]:
        o_txt = f"{x['odds']:.1f}倍" if x["odds"] else f"指数 {x['norm']}"
        main_html += (
            f'<div class="chip-main"><div class="bet-code">{x["code"]}</div>'
            f'<div class="bet-meta">{o_txt}</div></div>'
        )
    main_html += "</div>"
    st.markdown(main_html, unsafe_allow_html=True)

    st.markdown(f"### 🔥 穴の本命（{len(preds['ana_honmei'])}点）")
    st.markdown(
        f'<div class="form-pill">フォーメーション：{format_formation(preds["ana_honmei"])}</div>',
        unsafe_allow_html=True,
    )
    ah_html = '<div class="bet-grid">'
    for x in preds["ana_honmei"]:
        o_txt = f"{x['odds']:.1f}倍" if x["odds"] else f"穴 {x['ana_score']}"
        ah_html += (
            f'<div class="chip-ana-honmei"><div class="bet-code">{x["code"]}</div>'
            f'<div class="bet-meta">{o_txt}</div></div>'
        )
    ah_html += "</div>"
    st.markdown(ah_html, unsafe_allow_html=True)

    st.markdown(f"### 🛡️ 抑え（{len(preds['ana_osae'])}点）")
    st.markdown(
        f'<div class="form-pill">フォーメーション：{format_formation(preds["ana_osae"])}</div>',
        unsafe_allow_html=True,
    )
    ao_html = '<div class="bet-grid">'
    for x in preds["ana_osae"]:
        o_txt = f"{x['odds']:.1f}倍" if x["odds"] else f"穴 {x['ana_score']}"
        ao_html += (
            f'<div class="chip-ana-osae"><div class="bet-code">{x["code"]}</div>'
            f'<div class="bet-meta">{o_txt}</div></div>'
        )
    ao_html += "</div>"
    st.markdown(ao_html, unsafe_allow_html=True)

    with st.expander(f"🌀 煩悩目（遊び枠：{len(preds['bonno'])}点）を開く"):
        st.markdown(
            f'<div class="form-pill">フォーメーション：{format_formation(preds["bonno"])}</div>',
            unsafe_allow_html=True,
        )
        bn_html = '<div class="bet-grid">'
        for x in preds["bonno"]:
            o_txt = f"{x['odds']:.1f}倍" if x["odds"] else f"穴 {x['ana_score']}"
            bn_html += (
                f'<div class="chip-bonno"><div class="bet-code">{x["code"]}</div>'
                f'<div class="bet-meta">{o_txt}</div></div>'
            )
        bn_html += "</div>"
        st.markdown(bn_html, unsafe_allow_html=True)

    st.markdown("### 🚤 スタート展示イメージ（展示進入反映）")
    st.markdown(render_slit_svg(st.session_state.boats), unsafe_allow_html=True)

    st.markdown("### 📊 6艇評価（男女別体重基準・展示進入反映）")
    g_cols = st.columns([1, 1, 1, 1, 1, 1, 1.3, 1.3])
    for idx in range(6):
        b_raw = st.session_state.boats[idx]
        f_num = int(b_raw["frame"])
        is_f = str(b_raw.get("gender", "M")).upper() == "F"
        label = f"♀ {f_num}" if is_f else f"♂ {f_num}"
        with g_cols[idx]:
            if st.button(
                label,
                key=f"gender_toggle_{f_num}",
                use_container_width=True,
                type="primary" if is_f else "secondary",
            ):
                b_raw["gender"] = "M" if is_f else "F"
                st.rerun()
    with g_cols[6]:
        if st.button("全員男", key="all_male_btn", use_container_width=True):
            for b_raw in st.session_state.boats:
                b_raw["gender"] = "M"
            st.rerun()
    with g_cols[7]:
        if st.button("全員女", key="all_female_btn", use_container_width=True):
            for b_raw in st.session_state.boats:
                b_raw["gender"] = "F"
            st.rerun()

    for b in sorted(scored_boats, key=lambda x: x["score"], reverse=True):
        f = int(b["frame"])
        c = int(b["course"])
        fc = FRAME_COLORS[f]
        is_female = b["gender"] == "F"
        g_badge = '<span class="badge-gender-f">女</span>' if is_female else ""
        w_badge = ""
        if b["w_badge"] == "HEAVY":
            w_badge = '<span class="badge-weight-heavy">重め強減点</span>'
        elif b["w_badge"] == "WARN":
            w_badge = '<span class="badge-weight-warn">やや重</span>'
        mw = (
            f" 回{float(b['mawari_ashi']):.2f}"
            if b.get("mawari_ashi") not in (None, "")
            else ""
        )
        ch = (
            f" 直{float(b['chokusen']):.2f}"
            if b.get("chokusen") not in (None, "")
            else ""
        )
        st.markdown(
            f'<div class="marine-card" style="padding:8px 12px;margin-bottom:6px;">'
            f'<span class="badge-frame" style="background:{fc["bg"]};color:{fc["fg"]};'
            f'border:1px solid {fc["border"]};">{f}</span> '
            f"<b>{b['name']}</b>（{b['grade']}・<b>{c}コース</b>）{g_badge}{w_badge} "
            f'<span style="float:right;color:#0369A1;font-weight:900;">{b["score"]:.1f}pt</span><br>'
            f'<span style="font-size:0.8rem;color:#334155;">'
            f"勝率 {float(b['win_rate']):.2f} ／ モーター {b['motor_no'] or '-'}"
            f"({float(b['motor_rate_eff']):.1f}%) ／ 展示 {float(b['ex_time']):.2f} ／"
            f" ST .{int(round(float(b['ex_st'])*100)):02d} ／ 体重 {float(b['weight']):.1f}kg"
            f" (基準{b['w_base']:.0f}kg / {b['w_pen']:+.2f}){mw}{ch}</span></div>",
            unsafe_allow_html=True,
        )

# ------------------------------------------
# Tab 2: 出走・直前（統合・最大6枚OCR対応）
# ------------------------------------------
with tab2:
    st.markdown("### 📸 競艇日和 一括OCR（最大6枚：基本・直前情報・展示・モータ等）")
    st.caption(
        "「基本情報」「直前情報」「今節展示情報」「モータ情報」などをまとめて最大6枚までドロップできます。"
        "直前情報の進入並び・安定板・展示進入変化・体重・女子(♥)・展示・ST・回り足・直線・モーター2連率を統合反映します。"
    )
    race_files = st.file_uploader(
        f"スクショを選択（最大{MAX_RACE_OCR_FILES}枚）",
        type=["png", "jpg", "jpeg", "webp"],
        accept_multiple_files=True,
        key="race_ocr_uploader",
    )
    if race_files and len(race_files) > MAX_RACE_OCR_FILES:
        st.warning(
            f"最大{MAX_RACE_OCR_FILES}枚まで対応しています。先頭の{MAX_RACE_OCR_FILES}枚を解析します。"
        )
    active_race_files = (race_files or [])[:MAX_RACE_OCR_FILES]

    if st.button(
        f"🤖 出走・直前OCRを実行（{len(active_race_files)}枚）",
        type="primary",
        disabled=not active_race_files,
    ):
        imgs = [Image.open(f) for f in active_race_files]
        prompt = """
あなたは競艇日和（kyoteibiyori.com）のスクリーンショットOCR専門家です。
添付された複数枚の画像（基本情報・直前情報・今節展示情報・モータ情報など、最大6枚）を1レース分として統合し、以下のJSON形式のみを返してください。
{
  "venue": "場名(例: 浜名湖 / 大村)",
  "race_no": 3,
  "deadline": "18:34",
  "course_order": [1, 4, 2, 3, 5, 6],
  "weather": {
    "wind_dir": "無風",
    "wind_speed": 0.0,
    "wave": 0.0,
    "stabilizer": true,
    "ex_course_change": true
  },
  "boats": [
    {
      "frame": 1,
      "name": "中村辰也",
      "gender": "M",
      "grade": "A2",
      "win_rate": 5.89,
      "motor_no": "13",
      "motor_rate": 41.4,
      "weight": 52.1,
      "ex_time": 6.93,
      "tilt": 0.0,
      "course": 1,
      "ex_st": 0.17,
      "mawari_ashi": 6.30,
      "chokusen": 7.29
    }
  ]
}
ルール:
- 「安定板使用」バッジがあれば weather.stabilizer を true。
- 「展示進入変化」バッジがあれば weather.ex_course_change を true。
- 直前情報画面の「進入」行は、左から1コース〜6コースに並んでいる艇番（例: 1 4 2 3 5 6）なので、course_order に [1,4,2,3,5,6] を入れ、各艇の course にも実際の進入コース番号（1〜6）を入れてください。
- 選手名に♥マークがある場合は gender を "F"、なければ "M"。
- 直前情報の「回り足」「直線」があれば mawari_ashi / chokusen に数値で入れてください。
- モータ情報の「番号」行は motor_no（文字列）、「2連対率」行は motor_rate（数値）。
- 展示タイムは ex_time、STは ex_st（例: .17 -> 0.17）、体重は weight、チルトは tilt。
余計な説明文は不要です。
"""
        with st.spinner(f"Gemini OCRで{len(imgs)}枚を統合解析中..."):
            parsed = call_gemini_ocr(imgs, prompt)
        if parsed:
            st.session_state.pending_race_ocr = parsed
            st.rerun()
        else:
            st.warning("JSONとして抽出できませんでした。画像の鮮明さを確認してください。")

    st.divider()
    st.markdown("### 🌦 水面気象・直前バッジ（手修正）")
    wc1, wc2, wc3, wc4, wc5 = st.columns([1.4, 1, 1, 1, 1.2])
    with wc1:
        st.session_state.weather["wind_dir"] = st.text_input(
            "風向", value=st.session_state.weather["wind_dir"]
        )
    with wc2:
        st.session_state.weather["wind_speed"] = st.number_input(
            "風速(m)",
            0.0,
            20.0,
            float(st.session_state.weather["wind_speed"]),
            0.5,
        )
    with wc3:
        st.session_state.weather["wave"] = st.number_input(
            "波高(cm)", 0.0, 50.0, float(st.session_state.weather["wave"]), 1.0
        )
    with wc4:
        st.write("")
        st.session_state.weather["stabilizer"] = st.checkbox(
            "安定板あり", value=bool(st.session_state.weather["stabilizer"])
        )
    with wc5:
        st.write("")
        st.session_state.weather["ex_course_change"] = st.checkbox(
            "展示進入変化",
            value=bool(st.session_state.weather.get("ex_course_change", False)),
        )

    st.markdown("### ✏️ 6艇データ手修正（男52.0kg・女48.0kg基準）")
    for i in range(6):
        b = st.session_state.boats[i]
        f = int(b["frame"])
        g_cur = "F" if str(b.get("gender", "M")).upper() == "F" else "M"
        g_label = "女" if g_cur == "F" else "男"
        with st.expander(
            f"{f}号艇：{b['name']} [{g_label}]（{b['course']}C / M#{b['motor_no'] or '-'} /"
            f" 2連 {float(b['motor_rate']):.1f}% / 展示 {float(b['ex_time']):.2f} /"
            f" 体重 {float(b['weight']):.1f}kg）",
            expanded=(i == 0),
        ):
            r1 = st.columns([2, 1.2, 1.5, 1.2, 1.2])
            b["name"] = r1[0].text_input("選手名", b["name"], key=f"b_name_{f}")
            g_choice = r1[1].radio(
                "性別",
                ["男", "女"],
                index=1 if g_cur == "F" else 0,
                horizontal=True,
                key=f"b_gen_{f}",
            )
            b["gender"] = "F" if g_choice == "女" else "M"
            b["grade"] = r1[2].radio(
                "級",
                ["A1", "A2", "B1", "B2"],
                index=["A1", "A2", "B1", "B2"].index(b["grade"])
                if b["grade"] in ["A1", "A2", "B1", "B2"]
                else 2,
                horizontal=True,
                key=f"b_gr_{f}",
            )
            b["win_rate"] = r1[3].number_input(
                "勝率", 0.0, 10.0, float(b["win_rate"]), 0.01, key=f"b_wr_{f}"
            )
            b["motor_no"] = r1[4].text_input(
                "モーター番号", str(b["motor_no"]), key=f"b_mno_{f}"
            )

            r2 = st.columns(5)
            b["motor_rate"] = r2[0].number_input(
                "モーター2連率",
                0.0,
                100.0,
                float(b["motor_rate"]),
                0.1,
                key=f"b_mr_{f}",
            )
            b["weight"] = r2[1].number_input(
                "体重(kg)", 40.0, 75.0, float(b["weight"]), 0.1, key=f"b_wt_{f}"
            )
            b["ex_time"] = r2[2].number_input(
                "展示タイム", 6.00, 8.00, float(b["ex_time"]), 0.01, key=f"b_ex_{f}"
            )
            b["course"] = r2[3].radio(
                "進入コース",
                [1, 2, 3, 4, 5, 6],
                index=max(0, min(5, int(b["course"]) - 1)),
                horizontal=True,
                key=f"b_cr_{f}",
            )
            b["ex_st"] = r2[4].number_input(
                "展示ST", -0.20, 0.99, float(b["ex_st"]), 0.01, key=f"b_st_{f}"
            )

# ------------------------------------------
# Tab 3: モーター保持（画像OCR・CSV・単体追加）
# ------------------------------------------
with tab3:
    st.markdown(f"### ⚙ {st.session_state.venue} モーター保持データ")
    st.caption(
        f"保存先固定パス：`{STORE_PATH}`（画像OCR・CSV・単体追加で自動保持）"
    )

    motor_files = st.file_uploader(
        "📸 モーターランキング／一覧スクショをアップロード（最大6枚）",
        type=["png", "jpg", "jpeg", "webp"],
        accept_multiple_files=True,
        key="motor_ocr_uploader",
    )
    active_motor_files = (motor_files or [])[:MAX_RACE_OCR_FILES]
    if st.button(
        f"🤖 モーター画像OCRを実行（{len(active_motor_files)}枚）",
        type="primary",
        disabled=not active_motor_files,
    ):
        imgs = [Image.open(f) for f in active_motor_files]
        prompt = """
添付された競艇のモーターランキング表・モーター一覧スクリーンショットから、
モーター番号・2連対率（%）・メモ（評価や順位など）を抽出し、以下のJSON形式のみを返してください。
{
  "motors": [
    {"motor_no": "13", "rate": 41.4, "memo": "上位"},
    {"motor_no": "28", "rate": 38.2, "memo": "伸び型"}
  ]
}
余計な説明文は不要です。
"""
        with st.spinner("モーター画像をOCR解析中..."):
            parsed = call_gemini_ocr(imgs, prompt)
        norm_motors = normalize_motors_payload(parsed)
        if norm_motors:
            st.session_state.pending_motors_ocr = norm_motors
            st.rerun()
        else:
            st.warning("モーター情報を抽出できませんでした。画像の鮮明さを確認してください。")

    st.divider()
    csv_file = st.file_uploader(
        "モーターCSVを取込（列例: no,rate,memo）",
        type=["csv"],
        key="motor_csv_up",
    )
    if csv_file and st.button("📥 CSVをこの場に保存"):
        text = csv_file.getvalue().decode("utf-8-sig", errors="replace")
        reader = csv.DictReader(io.StringIO(text))
        venue_map = st.session_state.store.setdefault("motors", {}).setdefault(
            st.session_state.venue, {}
        )
        cnt = 0
        for row in reader:
            no = str(row.get("no") or row.get("モーター") or "").strip()
            if not no:
                continue
            try:
                rate = float(row.get("rate") or row.get("2連率") or 30.0)
            except Exception:
                rate = 30.0
            memo = str(row.get("memo") or row.get("メモ") or "").strip()
            venue_map[no] = {"rate": rate, "memo": memo}
            cnt += 1
        save_store(st.session_state.store)
        st.success(f"{cnt}件のモーターを保存しました。")
        st.rerun()

    mc1, mc2, mc3 = st.columns([1, 1, 2])
    m_no = mc1.text_input("モーター番号（単体追加）", key="m_add_no")
    m_rate = mc2.number_input("2連率(%)", 0.0, 100.0, 35.0, 0.1, key="m_add_rate")
    m_memo = mc3.text_input("メモ", key="m_add_memo")
    if st.button("➕ このモーターを保存"):
        if m_no.strip():
            vmap = st.session_state.store.setdefault("motors", {}).setdefault(
                st.session_state.venue, {}
            )
            vmap[m_no.strip()] = {"rate": float(m_rate), "memo": m_memo.strip()}
            save_store(st.session_state.store)
            st.success(f"モーター {m_no.strip()} を保存しました。")
            st.rerun()

    cur_motors = st.session_state.store.get("motors", {}).get(
        st.session_state.venue, {}
    )
    st.write(f"現在保存中：**{len(cur_motors)}件**")
    if cur_motors:
        st.dataframe(
            [
                {"番号": k, "2連率": v.get("rate"), "メモ": v.get("memo", "")}
                for k, v in sorted(cur_motors.items())
            ],
            use_container_width=True,
            hide_index=True,
        )
        if st.button(f"🗑️ {st.session_state.venue} のモーター情報を全削除"):
            st.session_state.store["motors"].pop(st.session_state.venue, None)
            save_store(st.session_state.store)
            st.toast(
                f"{st.session_state.venue} のモーター情報を削除しました", icon="🗑️"
            )
            st.rerun()

# ------------------------------------------
# Tab 4: オッズ入力
# ------------------------------------------
with tab4:
    st.markdown("### 💴 3連単オッズ入力（マトリクス表対応）")
    odds_files = st.file_uploader(
        "オッズ表スクショをアップロード",
        type=["png", "jpg", "jpeg", "webp"],
        accept_multiple_files=True,
        key="odds_ocr_up",
    )
    if st.button("🤖 オッズOCRを実行", type="primary", disabled=not odds_files):
        imgs = [Image.open(f) for f in odds_files]
        prompt = """
添付されたボートレース3連単オッズ表（マトリクス表含む）から、組番とオッズを抽出し、以下のJSON形式のみを返してください。
{"1-2-3": 6.5, "1-3-2": 8.4}
余計な文章は一切含めないでください。
"""
        with st.spinner("オッズ解析中..."):
            parsed = call_gemini_ocr(imgs, prompt)
        norm = normalize_odds_payload(parsed)
        if norm:
            st.session_state.pending_odds_ocr = norm
            st.rerun()
        else:
            st.warning("オッズが抽出できませんでした。")

    raw_txt = st.text_area(
        "手貼り入力（例: 1-2-3 6.5 を1行ずつ）",
        height=110,
        placeholder="1-2-3 6.5\n1-3-2 8.2\n1-2-4 11.4",
    )
    if st.button("📝 テキストオッズを反映"):
        added = 0
        for line in raw_txt.splitlines():
            m = re.search(
                r"([1-6]-[1-6]-[1-6])\s*[:,\s]\s*([0-9]+(?:\.[0-9]+)?)", line
            )
            if m:
                st.session_state.odds[m.group(1)] = float(m.group(2))
                added += 1
        st.success(f"{added}件のオッズを反映しました。")
        st.rerun()

    st.write(f"登録済みオッズ：**{len(st.session_state.odds)}点**")
    if st.session_state.odds and st.button("🧹 オッズをクリア"):
        st.session_state.odds = {}
        st.rerun()

# ------------------------------------------
# Tab 5: 結果・振り返り（.jsonl / .csv 出力）
# ------------------------------------------
with tab5:
    st.markdown("### 📊 レース結果・振り返りログ")
    st.caption(
        "予想目（本命／穴の本命6／抑え8／煩悩目12）と結果を自動照合して保存し、"
        "Geminiに読み込ませやすい `.jsonl` で出力できます。"
    )

    res_file = st.file_uploader(
        "結果画面スクショOCR（任意）",
        type=["png", "jpg", "jpeg", "webp"],
        key="res_ocr_up",
    )
    if res_file and st.button("🤖 結果スクショから読み取る"):
        prompt = """
ボートレースの結果画面から、以下のJSONのみ返してください。
{"combo": "1-2-3", "payout": 1240, "kimarite": "逃げ"}
"""
        with st.spinner("結果解析中..."):
            parsed = call_gemini_ocr([Image.open(res_file)], prompt)
        if isinstance(parsed, dict):
            st.session_state.pending_result_ocr = parsed
            st.success(f"抽出成功：{parsed}")
        else:
            st.warning("結果を抽出できませんでした。")

    def_res = st.session_state.pending_result_ocr or {}
    rc1, rc2, rc3 = st.columns(3)
    res_combo = rc1.text_input(
        "確定3連単（例: 1-2-3）", value=str(def_res.get("combo", ""))
    )
    res_payout = rc2.number_input(
        "払戻金（100円あたり）",
        100,
        1000000,
        int(def_res.get("payout", 1000) or 1000),
        10,
    )
    res_kimarite = rc3.text_input(
        "決まり手", value=str(def_res.get("kimarite", ""))
    )
    res_memo = st.text_input("振り返りメモ", value="")

    if st.button("💾 結果を照合して保存", type="primary"):
        c = res_combo.strip()
        if not re.fullmatch(r"[1-6]-[1-6]-[1-6]", c):
            st.error("確定3連単は `1-2-3` の形式で入力してください。")
        else:
            main_codes = [x["code"] for x in preds["main"]]
            ah_codes = [x["code"] for x in preds["ana_honmei"]]
            ao_codes = [x["code"] for x in preds["ana_osae"]]
            hit_tier = "ハズレ"
            if c in main_codes:
                hit_tier = "本命"
            elif c in ah_codes:
                hit_tier = "穴の本命"
            elif c in ao_codes:
                hit_tier = "抑え"
            elif any(x["code"] == c for x in preds["bonno"]):
                hit_tier = "煩悩目"

            record = {
                "saved_at": now_str(),
                "date": ymd_now,
                "venue": st.session_state.venue,
                "race_no": st.session_state.race_no,
                "deadline": st.session_state.deadline,
                "course_order": order_str,
                "result_combo": c,
                "payout_100": int(res_payout),
                "kimarite": res_kimarite.strip(),
                "hit_tier": hit_tier,
                "main_points": len(main_codes),
                "main_bets": main_codes,
                "ana_honmei": ah_codes,
                "ana_osae": ao_codes,
                "weather": st.session_state.weather,
                "memo": res_memo.strip(),
            }
            st.session_state.store.setdefault("race_logs", []).append(record)
            save_store(st.session_state.store)
            st.session_state.pending_result_ocr = None
            st.success(f"保存完了！判定：**{hit_tier}**")
            st.rerun()

    logs = st.session_state.store.get("race_logs", [])
    st.markdown(f"#### 保存済みログ（{len(logs)}件）")
    if logs:
        jsonl_str = "\n".join(json.dumps(r, ensure_ascii=False) for r in logs)
        csv_buf = io.StringIO()
        writer = csv.DictWriter(
            csv_buf,
            fieldnames=[
                "saved_at",
                "date",
                "venue",
                "race_no",
                "deadline",
                "course_order",
                "result_combo",
                "payout_100",
                "kimarite",
                "hit_tier",
                "main_points",
                "memo",
            ],
            extrasaction="ignore",
        )
        writer.writeheader()
        writer.writerows(logs)

        dc1, dc2 = st.columns(2)
        dc1.download_button(
            "⬇️ Gemini分析用 .jsonl をダウンロード",
            data=jsonl_str.encode("utf-8"),
            file_name=f"boachan_results_{ymd_now}.jsonl",
            mime="application/jsonl",
            use_container_width=True,
        )
        dc2.download_button(
            "⬇️ 一覧確認用 .csv をダウンロード",
            data=csv_buf.getvalue().encode("utf-8-sig"),
            file_name=f"boachan_results_{ymd_now}.csv",
            mime="text/csv",
            use_container_width=True,
        )
        st.dataframe(
            list(reversed(logs))[:30],
            use_container_width=True,
            hide_index=True,
        )

# ------------------------------------------
# Tab 6: 公式リンク
# ------------------------------------------
with tab6:
    st.markdown(
        f"### 🔗 {st.session_state.venue} {st.session_state.race_no}R"
        " 公式・関連リンク"
    )
    st.link_button(
        "📄 公式 出走表", urls["official_racelist"], use_container_width=True
    )
    st.link_button(
        "⏱ 公式 直前情報", urls["official_before"], use_container_width=True
    )
    st.link_button(
        "🌊 競艇日和 出走表", urls["biyori_shusso"], use_container_width=True
    )
    st.link_button(
        "📈 競艇日和 展開", urls["biyori_tenkai"], use_container_width=True
    )
    st.link_button("🏠 競艇日和 トップ", urls["biyori_top"], use_container_width=True)
    st.link_button(
        f"🏟 {st.session_state.venue} 公式HP", urls["venue_hp"], use_container_width=True
    )
