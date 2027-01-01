import base64
import csv
from datetime import datetime, timedelta, timezone
import hashlib
import io
import itertools
import json
from pathlib import Path
import re
import urllib.error
import urllib.request
import pandas as pd
import streamlit as st

try:
    from PIL import Image
except Exception:
    Image = None

try:
    from logic import (
        calc_scores as _logic_calc_scores,
        parse_ex_st_value as _logic_parse_ex_st_value,
    )
except Exception:
    _logic_calc_scores = None
    _logic_parse_ex_st_value = None

try:
    from motor_master import (
        infer_motor_rank,
        parse_motor_lines,
    )
except Exception:
    def infer_motor_rank(info: dict | None) -> str:
        if not info:
            return "中堅"
        r2 = float(info.get("rate2", 35.0) or 35.0)
        return "上位" if r2 >= 40.0 else ("下位" if r2 < 30.0 else "中堅")
    def parse_motor_lines(_: str, __: str) -> dict:
        return {}

st.set_page_config(
    page_title="ボート予想アプリ（ボーちゃん）",
    page_icon="🚤",
    layout="wide",
)

STORE_PATH = Path(".boachan_store.json")

WAKU_COLORS = {
    1: "#FFFFFF",
    2: "#1E293B",
    3: "#E11D48",
    4: "#2563EB",
    5: "#FACC15",
    6: "#16A34A",
}

WAKU_TEXT_COLORS = {
    1: "#0F172A",
    2: "#FFFFFF",
    3: "#FFFFFF",
    4: "#FFFFFF",
    5: "#0F172A",
    6: "#FFFFFF",
}

RANK_BADGE_STYLES = {
    "上位": ("#FEE2E2", "#B91C1C", "#EF4444"),
    "中堅": ("#FEF3C7", "#B45309", "#F59E0B"),
    "下位": ("#E2E8F0", "#475569", "#94A3B8"),
}

VENUES_24 = [
    "桐生", "戸田", "江戸川", "平和島", "多摩川", "浜名湖",
    "蒲郡", "常滑", "津", "三国", "びわこ", "住之江",
    "尼崎", "鳴門", "丸亀", "児島", "宮島", "徳山",
    "下関", "若松", "芦屋", "福岡", "唐津", "大村",
]

RACE_OPTIONS = ["〇R"] + [f"{i}R" for i in range(1, 13)]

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
    "gemini-2.5-flash",
    "gemini-2.5-flash-lite",
    "gemini-3.8-flash",
    "gemini-3.5-flash-lite",
]

DEFAULTS = [
    (1, "樋口亮", 29, "逃げ", 6.79, 0.0, 51.5, 6.77, "1-1-1-1-3-1-4-1", "3952/A2", "F0/L0", 0.14, "F.01", 1),
    (2, "飯山晃三", 13, "差し", 6.90, -0.5, 60.7, 4.79, "3-1-3-1-2-6-1", "4731/B1", "F0/L0", 0.16, ".09", 2),
    (3, "下條雄太郎", 30, "まくり差し", 6.87, 0.0, 52.1, 6.16, "2-3-1-4-3-4-1", "5368/A1", "F1/L0", 0.17, ".01", 3),
    (4, "八戸琉楓", 24, "まくり", 6.76, 0.0, 52.0, 6.06, "1-3-4-1-2-5-3-2", "3641/B2", "F0/L0", 0.17, ".14", 4),
    (5, "高木圭大", 62, "まくり", 6.88, 0.0, 52.5, 5.87, "4-4-1-1-1-3-2", "5226/B1", "F0/L0", 0.16, "F.02", 5),
    (6, "長嶺真季愛", 37, "差し", 6.86, 0.0, 50.5, 6.37, "3-2-3-2-2-2-2-2", "4857/B2", "F1/L0", 0.16, "F.09", 6),
]

st.markdown(
    """
    <style>
    .stApp { background: linear-gradient(180deg, #F0F9FF 0%, #FFFBEB 45%, #F8FAFC 100%); }
    .bc-hero {
        background: linear-gradient(120deg, #0C4A6E 0%, #0284C7 48%, #EA580C 100%);
        color: #FFFFFF; padding: 15px 20px; border-radius: 16px; margin-bottom: 12px;
        box-shadow: 0 8px 20px rgba(12, 74, 110, 0.18);
    }
    .bc-hero-row { display: flex; align-items: baseline; flex-wrap: wrap; gap: 10px; }
    .bc-hero-title { font-size: 22px; font-weight: 900; letter-spacing: 0.02em; }
    .bc-hero-sub { font-size: 11px; font-weight: 700; background: rgba(255,255,255,0.18); padding: 2px 8px; border-radius: 999px; color: #FEF08A; }
    .bc-hero-desc { margin-top: 4px; font-size: 12px; color: #E0F2FE; }

    .bc-banner {
        border-radius: 14px; padding: 12px 16px; margin-bottom: 12px;
        border: 1px solid #CBD5E1; display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 8px;
    }
    .bc-banner-honmei { background: linear-gradient(90deg, #EFF6FF 0%, #ECFDF5 100%); border-left: 7px solid #16A34A; }
    .bc-banner-ana { background: linear-gradient(90deg, #FFF1F2 0%, #FFF7ED 100%); border-left: 7px solid #EA580C; }
    .bc-pill { display: inline-block; padding: 3px 9px; border-radius: 999px; font-size: 11px; font-weight: 800; margin-left: 6px; }
    .bc-pill-green { background: #DCFCE7; color: #15803D; border: 1px solid #86EFAC; }
    .bc-pill-orange { background: #FFEDD5; color: #C2410C; border: 1px solid #FDBA74; }
    .bc-pill-yellow { background: #FEF9C3; color: #A16207; border: 1px solid #FDE047; }
    .bc-pill-red { background: #FFE4E6; color: #BE123C; border: 1px solid #FDA4AF; }

    .bc-panel {
        background: #FFFFFF; border: 1px solid #E2E8F0; border-radius: 14px;
        padding: 12px 14px; margin-bottom: 12px; box-shadow: 0 3px 10px rgba(15,23,42,0.05);
    }
    .bc-panel-title { font-size: 14px; font-weight: 900; color: #0F172A; margin-bottom: 8px; display: flex; align-items: center; flex-wrap: wrap; gap: 8px; }

    .bet-chip-wrap { display: flex; flex-wrap: wrap; gap: 8px; margin: 8px 0 10px 0; }
    .bet-chip {
        display: inline-flex; align-items: baseline; gap: 5px; padding: 6px 12px;
        border-radius: 10px; font-size: 15px; font-weight: 900;
        background: #FFFFFF; border: 2px solid #0F172A; color: #0F172A;
        box-shadow: 0 2px 5px rgba(15,23,42,0.08);
    }
    .bet-chip-honmei { border-color: #E11D48; background: linear-gradient(135deg, #FFF1F2 0%, #FFFFFF 100%); color: #9F1239; }
    .bet-chip-ana { border-color: #EA580C; background: linear-gradient(135deg, #FFF7ED 0%, #FEF9C3 100%); color: #9A3412; }
    .bet-chip-value { border-color: #16A34A; background: linear-gradient(135deg, #F0FDF4 0%, #DCFCE7 100%); color: #166534; }
    .bet-chip-warn { border-color: #EAB308; background: #FEFCE8; color: #854D0E; }
    .bet-chip-low { border-style: dashed; border-color: #94A3B8; background: #F1F5F9; color: #64748B; opacity: 0.78; box-shadow: none; }
    .bet-odds { font-size: 11px; font-weight: 800; padding: 1px 5px; border-radius: 5px; background: rgba(255,255,255,0.85); }

    .form-box {
        background: linear-gradient(90deg, #FEF3C7 0%, #FFEDD5 50%, #DCFCE7 100%);
        border: 1.5px solid #F59E0B; border-radius: 10px; padding: 8px 12px;
        font-size: 13px; font-weight: 900; color: #0F172A; margin-bottom: 12px;
    }

    .bc-boat-card {
        background: #FFFFFF; border: 1px solid #CBD5E1; border-radius: 12px;
        padding: 9px 12px; margin-bottom: 7px; display: flex; justify-content: space-between; align-items: center; gap: 8px;
        box-shadow: 0 2px 6px rgba(15,23,42,0.04);
    }
    .bc-waku {
        display: inline-flex; align-items: center; justify-content: center;
        width: 34px; height: 34px; border-radius: 9px; font-weight: 900; font-size: 15px;
        border: 2px solid #0F172A; flex-shrink: 0;
    }
    .bc-chip {
        display: inline-block; background: #F1F5F9; color: #334155;
        border-radius: 6px; padding: 1px 7px; font-size: 11px; font-weight: 700; margin-right: 4px; margin-top: 2px;
    }
    .bc-score-box { text-align: right; min-width: 72px; }
    .bc-score { font-size: 20px; font-weight: 900; line-height: 1.1; }
    .bc-score-bar { width: 72px; height: 6px; background: #E2E8F0; border-radius: 999px; overflow: hidden; margin-top: 4px; }
    .bc-score-fill { height: 100%; border-radius: 999px; }
    </style>
    """,
    unsafe_allow_html=True,
)


def parse_float_safe(raw) -> float | None:
    if raw is None:
        return None
    if isinstance(raw, (int, float)):
        return float(raw)
    s = str(raw).strip().translate(str.maketrans("０１２３４５６７８９．－", "0123456789.-"))
    m = re.search(r"(-?\d+(?:\.\d+)?)", s)
    if not m:
        return None
    try:
        return float(m.group(1))
    except ValueError:
        return None


def norm_player_key(name: str) -> str:
    return str(name or "").replace(" ", "").replace("\u3000", "").strip()


def normalize_venue_name(raw_name: str | None) -> str | None:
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


def normalize_race_no(raw_race: str | None) -> str:
    s = str(raw_race or "").strip().upper()
    m = re.search(r"(\d{1,2})\s*R?", s)
    if m:
        n = int(m.group(1))
        if 1 <= n <= 12:
            return f"{n}R"
    return "〇R"


def rank_from_rate2(rate2: float | None) -> str:
    if rate2 is None:
        return "中堅"
    if rate2 >= 40.0:
        return "上位"
    if rate2 < 30.0:
        return "下位"
    return "中堅"


@st.cache_data(show_spinner=False)
def load_motors_csv(path_str: str) -> dict:
    candidates = [Path(path_str), Path("motor.csv")]
    p = next((c for c in candidates if c.exists()), None)
    if p is None:
        return {}

    rows = []
    for enc in ("cp932", "shift_jis", "utf-8-sig", "utf-8"):
        try:
            with p.open("r", encoding=enc, newline="") as f:
                rows = list(csv.reader(f))
            break
        except Exception:
            continue
    if not rows:
        return {}

    target_venue = "大村"
    for r in rows[:6]:
        joined = "".join(r).replace("\u3000", "").replace(" ", "")
        detected = normalize_venue_name(joined)
        if detected:
            target_venue = detected
            break

    header_idx = None
    for i, r in enumerate(rows[:20]):
        joined = "".join(r)
        if "番号" in joined and "2連率" in joined:
            header_idx = i
            break
    if header_idx is None:
        return {}

    result: dict[tuple[str, int], dict] = {}
    for r in rows[header_idx + 1:]:
        if len(r) < 6:
            continue
        raw_no = str(r[0]).strip().replace('"', "")
        if not raw_no.isdigit():
            continue
        m_no = int(raw_no)
        rate2 = parse_float_safe(r[5])
        if rate2 is None:
            rate2 = 35.0
        win_rate = parse_float_safe(r[4]) if len(r) > 4 else None
        best_time = str(r[28]).strip() if len(r) > 28 else ""
        result[(target_venue, m_no)] = {
            "rate2": rate2,
            "win_rate": win_rate,
            "rank": rank_from_rate2(rate2),
            "best_time": best_time,
        }
    return result


def normalize_ex_st_str(raw: str) -> str:
    s = str(raw or "").strip().upper().translate(str.maketrans("０１２３４５６７８９．", "0123456789."))
    s = re.sub(r"\s+", "", s)
    if not s or s in ("-", "—"):
        return ""
    if s.startswith("F") and not s.startswith("F."):
        m = re.search(r"(\d+(?:\.\d+)?)", s)
        if m:
            val = float(m.group(1))
            if val >= 1.0:
                val = val / 100.0
            return f"F.{int(round(val * 100)):02d}"
    return s


def parse_ex_st_value(ex_st_text: str) -> tuple[bool, float | None]:
    if _logic_parse_ex_st_value is not None:
        try:
            res = _logic_parse_ex_st_value(ex_st_text)
            if isinstance(res, tuple) and len(res) == 2:
                return bool(res[0]), res[1]
        except Exception:
            pass
    s = normalize_ex_st_str(ex_st_text)
    if not s:
        return False, None
    is_f = s.startswith("F")
    num_m = re.search(r"(\d+(?:\.\d+)?)", s)
    if not num_m:
        return is_f, None
    val = float(num_m.group(1))
    if val >= 1.0:
        val = val / 100.0
    return is_f, val


def parse_flying_count(fl_text: str) -> int:
    m = re.search(r"F\s*(\d+)", str(fl_text or ""), re.IGNORECASE)
    return int(m.group(1)) if m else 0


def parse_odds_lines(text: str) -> dict[str, float]:
    out: dict[str, float] = {}
    for line in str(text or "").splitlines():
        m = re.search(r"([1-6])\s*[-=]\s*([1-6])\s*[-=]\s*([1-6])\s+([0-9]+(?:\.[0-9]+)?)", line)
        if m:
            combo = f"{m.group(1)}-{m.group(2)}-{m.group(3)}"
            out[combo] = float(m.group(4))
    return out


def normalize_combo_key(raw: str) -> str | None:
    m = re.search(r"([1-6])\s*[-=]\s*([1-6])\s*[-=]\s*([1-6])", str(raw or ""))
    if not m:
        return None
    a, b, c = int(m.group(1)), int(m.group(2)), int(m.group(3))
    if len({a, b, c}) < 3:
        return None
    return f"{a}-{b}-{c}"


def load_persistent_store() -> dict:
    if not STORE_PATH.exists():
        return {}
    try:
        return json.loads(STORE_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {}


def save_persistent_store() -> None:
    try:
        motor_details_serial = {
            f"{v}__{m}": info
            for (v, m), info in st.session_state.get("motor_details", {}).items()
        }
        session_motors_serial = {
            f"{v}__{m}": info
            for (v, m), info in st.session_state.get("session_motors", {}).items()
        }
        race_entries = {
            k: v for k, v in st.session_state.items()
            if isinstance(k, str) and k.startswith((
                "player_", "motor_", "rank_", "style_", "ex_", "tilt_",
                "weight_", "nat_", "series_", "reg_", "fl_", "st_", "ex_st_", "course_"
            ))
        }
        payload = {
            "venue_idx": st.session_state.get("ctrl_venue_idx", 23),
            "race_no": st.session_state.get("ctrl_race_no", "〇R"),
            "wind_dir": st.session_state.get("ctrl_wind_dir", "なし"),
            "wind_speed": st.session_state.get("ctrl_wind_speed", 2.0),
            "stabilizer": st.session_state.get("ctrl_stabilizer", False),
            "motor_details": motor_details_serial,
            "session_motors": session_motors_serial,
            "odds_map": st.session_state.get("odds_map", {}),
            "race_entries": race_entries,
        }
        STORE_PATH.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass


def restore_persistent_store_once() -> None:
    if st.session_state.get("_store_restored"):
        return
    st.session_state["_store_restored"] = True
    data = load_persistent_store()
    if not data:
        return

    st.session_state.setdefault("ctrl_venue_idx", int(data.get("venue_idx", 23)))
    saved_r = data.get("race_no", "〇R")
    st.session_state.setdefault("ctrl_race_no", saved_r if saved_r in RACE_OPTIONS else "〇R")
    st.session_state.setdefault("ctrl_wind_dir", data.get("wind_dir", "なし"))
    ws = parse_float_safe(data.get("wind_speed"))
    st.session_state.setdefault("ctrl_wind_speed", ws if ws is not None else 2.0)
    st.session_state.setdefault("ctrl_stabilizer", bool(data.get("stabilizer", False)))

    md_map = st.session_state.setdefault("motor_details", {})
    for key_str, info in (data.get("motor_details") or {}).items():
        if "__" in key_str:
            v, m = key_str.split("__", 1)
            try:
                md_map[(v, int(m))] = info
            except ValueError:
                pass

    sm_map = st.session_state.setdefault("session_motors", {})
    for key_str, info in (data.get("session_motors") or {}).items():
        if "__" in key_str:
            v, m = key_str.split("__", 1)
            try:
                sm_map[(v, int(m))] = info
            except ValueError:
                pass

    st.session_state.setdefault("odds_map", dict(data.get("odds_map") or {}))
    for k, v in (data.get("race_entries") or {}).items():
        st.session_state.setdefault(k, v)


def optimize_image_for_api(raw_bytes: bytes, mime_type: str) -> tuple[bytes, str]:
    if Image is None:
        return raw_bytes, mime_type or "image/jpeg"
    try:
        img = Image.open(io.BytesIO(raw_bytes)).convert("RGB")
        max_side = 1280
        w, h = img.size
        if max(w, h) > max_side:
            scale = max_side / float(max(w, h))
            img = img.resize((max(1, int(w * scale)), max(1, int(h * scale))), Image.Resampling.LANCZOS)
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=75, optimize=True)
        return buf.getvalue(), "image/jpeg"
    except Exception:
        return raw_bytes, mime_type or "image/jpeg"


def fallback_calc_scores(
    boats: list[dict],
    venue: str,
    wind_dir: str,
    wind_speed: float,
    bio_enabled: bool,
    f_penalty_enabled: bool,
    stabilizer_enabled: bool = False,
    best_zenken: float | None = None,
) -> list[dict]:
    course_base = {1: 18.0, 2: 11.0, 3: 10.0, 4: 8.5, 5: 5.5, 6: 3.5}
    rank_bonus = {"上位": 8.0, "中堅": 2.0, "下位": -4.0}
    venue_in_bias = 3.0 if venue in ("大村", "徳山") else 0.0

    scored = []
    for b in boats:
        w = int(b.get("waku", 1))
        c = int(b.get("course", w))
        nat = float(b.get("nat_rate", 5.0) or 5.0)
        ex = float(b.get("ex_time", 6.80) or 6.80)
        tilt = float(b.get("tilt", 0.0) or 0.0)
        m_rate2 = b.get("motor_rate2")
        f_cnt = parse_flying_count(b.get("fl_text", ""))
        _, st_val = parse_ex_st_value(b.get("ex_st", ""))

        score = course_base.get(w, 5.0) + (nat * 3.2)
        if w == 1:
            score += venue_in_bias
            if wind_dir == "向かい" and wind_speed >= 4.0:
                score -= min(12.0, (wind_speed - 3.0) * (1.2 if stabilizer_enabled else 2.2))
            elif wind_dir == "追い" and wind_speed >= 3.0:
                score += min(6.0, wind_speed * 1.0)
        else:
            if wind_dir == "向かい" and wind_speed >= 4.0 and c in (2, 3, 4):
                score += min(8.0, (wind_speed - 3.0) * (1.0 if stabilizer_enabled else 1.6))
            if c in (3, 4) and tilt >= 0.5:
                score += 4.5

        if stabilizer_enabled:
            if c == 1:
                score += 4.0
            elif c in (2, 3):
                score += 2.5
            elif c >= 4:
                score -= 2.0

        score += rank_bonus.get(b.get("motor_rank", "中堅"), 2.0)
        if m_rate2 is not None:
            score += (float(m_rate2) - 35.0) * 0.25

        score += (6.82 - ex) * 18.0

        # 体重ペナルティ（基準52.0kg・+3kgごとに不利、60kg以上はかなり不利）
        weight = float(b.get("weight", 52.0) or 52.0)
        weight_diff = weight - 52.0
        weight_tag = ""
        if weight >= 60.0:
            score -= 11.0
            weight_tag = f"超重 {weight:.1f}kg"
        elif weight_diff >= 6.0:
            score -= 6.0
            weight_tag = f"重め {weight:.1f}kg"
        elif weight_diff >= 3.0:
            score -= 3.0
            weight_tag = f"+体重 {weight:.1f}kg"

        # 前検タイムを最優先の機力加点として扱う
        if best_zenken is not None and b.get("zenken_time") is not None:
            diff = float(b["zenken_time"]) - best_zenken
            if diff <= 0.02:
                score += 6.0
            elif diff <= 0.05:
                score += 2.5

        if st_val is not None:
            if st_val <= 0.08:
                score += 5.0
                st_tag = "ST速"
            elif st_val >= 0.22:
                score -= 5.0
                st_tag = "ST遅"
            else:
                st_tag = ""
        else:
            st_tag = ""

        if f_penalty_enabled and f_cnt > 0:
            score -= f_cnt * 6.5
        if bio_enabled and w in (3, 4, 5):
            score += 1.0

        item = dict(b)
        item["f_count"] = f_cnt
        item["st_tag"] = st_tag
        item["weight_tag"] = weight_tag
        item["score"] = round(max(1.0, score), 2)
        scored.append(item)

    scored.sort(key=lambda x: x["score"], reverse=True)
    return scored


def calc_scores_safe(boats, venue, wind_dir, wind_speed, bio_enabled, f_penalty_enabled, stabilizer_enabled, best_zenken):
    has_weight_penalty = any(float(b.get("weight", 52.0) or 52.0) >= 55.0 for b in boats)
    if stabilizer_enabled or has_weight_penalty or _logic_calc_scores is None:
        return fallback_calc_scores(boats, venue, wind_dir, wind_speed, bio_enabled, f_penalty_enabled, stabilizer_enabled, best_zenken)
    try:
        res = _logic_calc_scores(
            boats, venue=venue, wind_dir=wind_dir, wind_speed=wind_speed,
            bio_enabled=bio_enabled, f_penalty_enabled=f_penalty_enabled, best_zenken=best_zenken,
        )
        if isinstance(res, list) and len(res) == 6:
            return [{**b, "f_count": parse_flying_count(b.get("fl_text", "")), "st_tag": b.get("st_tag", "")} for b in res]
    except Exception:
        pass
    return fallback_calc_scores(boats, venue, wind_dir, wind_speed, bio_enabled, f_penalty_enabled, stabilizer_enabled, best_zenken)


def calc_upset_probability(ranked: list[dict], venue: str, wind_dir: str, wind_speed: float, stabilizer_enabled: bool = False) -> float:
    top1 = ranked[0] if ranked else {}
    top2 = ranked[1] if len(ranked) > 1 else {}
    w1_boat = next((b for b in ranked if b.get("waku") == 1), {})
    gap = float(top1.get("score", 0)) - float(top2.get("score", 0))

    prob = 22.0
    if top1.get("waku") != 1:
        prob += 24.0
    if gap < 4.0:
        prob += 14.0
    elif gap < 8.0:
        prob += 6.0
    if w1_boat.get("f_count", 0) > 0:
        prob += 10.0
    if w1_boat.get("motor_rank") == "下位":
        prob += 10.0
    if float(w1_boat.get("weight", 52.0) or 52.0) >= 60.0:
        prob += 10.0
    if wind_dir == "向かい" and wind_speed >= 5.0:
        prob += 6.0 if stabilizer_enabled else 12.0
    if stabilizer_enabled:
        prob -= 8.0
    if venue in ("戸田", "江戸川", "平和島"):
        prob += 6.0
    elif venue in ("大村", "徳山"):
        prob -= 8.0
    return round(max(5.0, min(92.0, prob)), 1)


def build_main_bets_exact(ranked: list[dict], points: int) -> tuple[list[str], str]:
    points = max(4, min(6, int(points)))
    top = [int(b["waku"]) for b in ranked[:4]] or [1, 2, 3, 4]
    w1, w2, w3, w4 = (top + [1, 2, 3, 4])[:4]
    candidates, seen = [], set()

    def add(combo):
        a, b, c = combo
        if len({a, b, c}) < 3:
            return
        k = f"{a}-{b}-{c}"
        if k not in seen:
            seen.add(k)
            candidates.append(k)

    for c in [(w1, w2, w3), (w1, w3, w2), (w1, w2, w4), (w1, w4, w2), (w1, w3, w4), (w2, w1, w3), (w3, w1, w2), (w2, w3, w1)]:
        add(c)
    if w1 != 1:
        add((1, w1, w2))
        add((w1, 1, w2))

    selected = candidates[:points]
    f1 = "".join(map(str, sorted({int(x.split("-")[0]) for x in selected})))
    f2 = "".join(map(str, sorted({int(x.split("-")[1]) for x in selected})))
    f3 = "".join(map(str, sorted({int(x.split("-")[2]) for x in selected})))
    return selected, f"{f1}-{f2}-{f3}"


def build_upset_bets_unlimited(ranked: list[dict]) -> list[str]:
    by_score = [int(b["waku"]) for b in ranked]
    outsiders = [w for w in by_score if w >= 3] or [3, 4, 5, 6]
    axis_pool = outsiders[:3]
    partner_pool = by_score[:5]
    bets, seen = [], set()
    for a, b, c in itertools.permutations(partner_pool, 3):
        if a in axis_pool and (b in axis_pool or c in axis_pool or a >= 4):
            k = f"{a}-{b}-{c}"
            if k not in seen:
                seen.add(k)
                bets.append(k)
        if len(bets) >= 18:
            break
    return bets


def summarize_formations(bets: list[str]) -> list[str]:
    grouped: dict[int, tuple[set[int], set[int]]] = {}
    for combo in bets:
        parts = combo.split("-")
        if len(parts) != 3:
            continue
        a, b, c = int(parts[0]), int(parts[1]), int(parts[2])
        grouped.setdefault(a, (set(), set()))
        grouped[a][0].add(b)
        grouped[a][1].add(c)
    return [f"{a}-{''.join(map(str, sorted(s2)))}-{''.join(map(str, sorted(s3)))}" for a, (s2, s3) in sorted(grouped.items())]


def evaluate_bet_chip_style(combo: str, idx: int, total_bets: int, race_odds: dict[str, float], mode: str) -> tuple[str, str]:
    odds = race_odds.get(combo)
    odds_txt = f"{odds:.1f}倍" if isinstance(odds, (int, float)) and odds > 0 else ""
    if odds is None:
        if mode == "穴表示":
            return ("bet-chip-ana" if idx < 3 else "bet-chip-warn", "")
        return ("bet-chip-honmei" if idx == 0 else "bet-chip-value", "")

    all_vals = [v for v in race_odds.values() if isinstance(v, (int, float)) and v > 0]
    min_odds = min(all_vals) if all_vals else odds
    is_too_cheap = (odds <= 4.5 and total_bets >= 4 and (min_odds == odds or odds <= min_odds * 1.25))
    if (is_too_cheap and idx == 0) or (odds <= 3.5 and idx > 0):
        return ("bet-chip-low", odds_txt)
    if odds >= 15.0:
        return ("bet-chip-ana", odds_txt)
    if odds >= 8.0:
        return ("bet-chip-value", odds_txt)
    if idx == 0:
        return ("bet-chip-honmei", odds_txt)
    return ("bet-chip-warn", odds_txt)


def render_bet_chips(bets: list[str], race_odds: dict[str, float], mode: str) -> str:
    chips = []
    for idx, combo in enumerate(bets):
        css_cls, odds_txt = evaluate_bet_chip_style(combo, idx, len(bets), race_odds, mode)
        odds_html = f'<span class="bet-odds">{odds_txt}</span>' if odds_txt else ""
        chips.append(f'<span class="bet-chip {css_cls}">{combo}{odds_html}</span>')
    return f'<div class="bet-chip-wrap">{"".join(chips)}</div>'


def render_exhibition_visual(boats: list[dict], wind_dir: str, wind_speed: float) -> str:
    by_course = sorted(boats, key=lambda x: (int(x.get("course", x.get("waku", 1))), int(x.get("waku", 1))))
    ex_vals = [float(b.get("ex_time", 6.80) or 6.80) for b in boats]
    best_ex = min(ex_vals) if ex_vals else 6.80

    def boat_svg(fill: str, stroke: str) -> str:
        return (
            f'<svg width="46" height="22" viewBox="0 0 46 22" style="display:block;filter:drop-shadow(0 2px 2px rgba(0,0,0,0.28));">'
            f'<path d="M4,11 L10,5 L32,5 L43,11 L32,17 L10,17 Z" fill="{fill}" stroke="{stroke}" stroke-width="1.8"/>'
            f'<rect x="14" y="8" width="12" height="6" rx="2" fill="rgba(255,255,255,0.45)"/>'
            f'<rect x="2" y="8" width="4" height="6" rx="1" fill="#0F172A"/>'
            f'</svg>'
        )

    rows_html = []
    for lane_idx, b in enumerate(by_course, start=1):
        w = int(b.get("waku", lane_idx))
        bg = WAKU_COLORS[w]
        fg = WAKU_TEXT_COLORS[w]
        boat_stroke = "#0F172A" if w in (1, 5) else "#FFFFFF"
        ex = float(b.get("ex_time", 6.80) or 6.80)
        ex_diff = ex - best_ex
        st_txt = str(b.get("ex_st") or "-")
        is_f, st_val = parse_ex_st_value(st_txt)

        if is_f:
            st_color = "#EF4444"
            boat_right_px = 6
        elif st_val is not None:
            st_color = "#15803D" if st_val <= 0.10 else ("#B45309" if st_val <= 0.18 else "#334155")
            boat_right_px = max(24, min(115, int(24 + st_val * 290)))
        else:
            st_color = "#64748B"
            boat_right_px = 70

        ex_tag = "最速" if ex_diff <= 0.001 else f"+{ex_diff:.2f}"
        ex_badge_bg = "#DCFCE7" if ex_diff <= 0.001 else ("#FEF3C7" if ex_diff <= 0.04 else "#F1F5F9")
        ex_badge_fg = "#166534" if ex_diff <= 0.001 else ("#92400E" if ex_diff <= 0.04 else "#475569")

        rows_html.append(
            f'<div style="display:grid;grid-template-columns:56px 1fr 64px 96px;gap:8px;align-items:center;'
            f'border-bottom:1px solid rgba(255,255,255,0.45);padding:5px 8px;">'
            f'<div style="display:flex;align-items:center;gap:4px;">'
            f'<span style="font-size:11px;font-weight:900;color:#0C4A6E;">{lane_idx}C</span>'
            f'<span class="bc-waku" style="width:26px;height:26px;font-size:13px;background:{bg};color:{fg};">{w}</span>'
            f'</div>'
            f'<div style="position:relative;height:30px;overflow:hidden;border-radius:6px;'
            f'background:linear-gradient(180deg,rgba(255,255,255,0.22) 0%,rgba(2,132,199,0.08) 100%);">'
            f'<div style="position:absolute;top:0;bottom:0;right:26px;width:4px;background:#FACC15;box-shadow:0 0 4px rgba(250,204,21,0.9);"></div>'
            f'<div style="position:absolute;top:4px;right:{boat_right_px}px;">{boat_svg(bg, boat_stroke)}</div>'
            f'</div>'
            f'<div style="font-size:13px;font-weight:900;color:{st_color};text-align:center;'
            f'background:rgba(255,255,255,0.88);border-radius:6px;padding:2px 4px;">{st_txt}</div>'
            f'<div style="text-align:right;">'
            f'<span style="display:inline-block;background:{ex_badge_bg};color:{ex_badge_fg};'
            f'padding:2px 6px;border-radius:6px;font-size:11px;font-weight:800;">{ex:.2f} ({ex_tag})</span>'
            f'</div>'
            f'</div>'
        )

    wind_arrow = {"向かい": "⬅ 向かい", "追い": "➡ 追い", "左横": "⬆ 左横", "右横": "⬇ 右横"}.get(wind_dir, "● なし")
    return (
        f'<div class="bc-panel" style="padding:12px 12px 10px 12px;">'
        f'<div class="bc-panel-title">🚤 スタート展示（進入・STライン） '
        f'<span class="bc-pill bc-pill-orange">{wind_arrow} {wind_speed:.1f}m</span>'
        f'<span class="bc-pill bc-pill-green">最速展示 {best_ex:.2f}</span></div>'
        f'<div style="border-radius:12px;overflow:hidden;border:2px solid #0284C7;'
        f'background:linear-gradient(180deg,#7DD3FC 0%,#38BDF8 50%,#0EA5E9 100%);">'
        f'<div style="display:grid;grid-template-columns:56px 1fr 64px 96px;gap:8px;padding:4px 8px;'
        f'background:#0C4A6E;color:#FFFFFF;font-size:11px;font-weight:800;">'
        f'<div>コース</div><div style="text-align:center;">並び（黄線＝スタートライン）</div>'
        f'<div style="text-align:center;">ST</div><div style="text-align:right;">展示タイム</div>'
        f'</div>'
        f'{"".join(rows_html)}'
        f'</div>'
        f'</div>'
    )


def get_gemini_api_key() -> str:
    try:
        key = st.secrets.get("GEMINI_API_KEY", "")
        if key:
            return str(key).strip()
    except Exception:
        pass
    return str(st.session_state.get("runtime_gemini_api_key", "")).strip()


@st.cache_data(show_spinner=False, ttl=3600)
def cached_gemini_vision(images_digest: str, images_payload: tuple[tuple[bytes, str], ...], prompt_text: str, api_key: str) -> dict | list:
    parts = [{"text": prompt_text}]
    for raw_bytes, mime_type in images_payload:
        parts.append({
            "inline_data": {
                "mime_type": mime_type or "image/jpeg",
                "data": base64.b64encode(raw_bytes).decode("ascii"),
            }
        })
    payload = {"contents": [{"parts": parts}], "generationConfig": {"temperature": 0.1, "responseMimeType": "application/json"}}
    last_err = None
    for model_name in GEMINI_MODELS:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent?key={api_key}"
        req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), headers={"Content-Type": "application/json"}, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=35) as resp:
                body = json.loads(resp.read().decode("utf-8"))
            candidates = body.get("candidates") or []
            if not candidates:
                raise RuntimeError(f"{model_name} から候補が返りませんでした。")
            text_out = "".join(p.get("text", "") for p in (candidates[0].get("content", {}).get("parts") or [])).strip()
            cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", text_out, flags=re.IGNORECASE | re.DOTALL).strip()
            return json.loads(cleaned)
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", errors="replace")
            last_err = f"HTTP {e.code} ({model_name}): {detail[:200]}"
            if e.code in (503, 429, 404, 504, 400):
                continue
            raise RuntimeError(last_err) from e
        except (TimeoutError, urllib.error.URLError) as e:
            last_err = f"通信エラー ({model_name}): {e}"
            continue
    raise RuntimeError(f"解析失敗: {last_err}")


def call_gemini_vision(images: list[tuple[bytes, str]], prompt_text: str, api_key: str) -> dict | list:
    opt_tuple = tuple(optimize_image_for_api(b, m) for b, m in images)
    h = hashlib.sha256(prompt_text.encode("utf-8"))
    for b, _ in opt_tuple:
        h.update(b)
    return cached_gemini_vision(h.hexdigest(), opt_tuple, prompt_text, api_key)


def as_dict_response(res) -> dict:
    if isinstance(res, dict):
        return res
    return {}


def extract_entry_from_images(images: list[tuple[bytes, str]], api_key: str) -> dict:
    prompt = (
        "競艇の出走表スクショから1〜6号艇をJSONのみで抽出。Rが不明ならnull。"
        'スキーマ: {"venue":null,"race_no":null,"boats":[{"waku":1,"player":"","reg_class":"","fl_text":"","avg_st":0.16,"nat_rate":6.92,"motor_no":45,"motor_rate2":41.44,"series_results":""}]}'
    )
    return as_dict_response(call_gemini_vision(images, prompt, api_key))


def extract_chokuzen_from_images(images: list[tuple[bytes, str]], api_key: str) -> dict:
    prompt = (
        "競艇の直前情報・展示情報・基本情報スクショ（複数枚可）から気象と1〜6号艇をJSONのみで抽出。"
        "展示情報・水面気象情報の画像を優先。"
        "wind_speedは単位なしの数値のみ（例: 5）。"
        "wind_dirは水面気象情報の矢印で判定（START線に向かう右向き矢印=向かい、左向き=追い、上=左横、下=右横、不明ならnull）。"
        "展示タイム(ex_time)は数値（例: 7.06）、展示ST(ex_st)は文字列（例: .07 や F.05）。"
        'スキーマ: {"weather":{"wind_dir":null,"wind_speed":null},'
        '"boats":[{"waku":1,"weight":52.1,"ex_time":7.06,"tilt":0.0,"course":1,"ex_st":".07"}]}'
    )
    return as_dict_response(call_gemini_vision(images, prompt, api_key))


def extract_motor_table_from_images(images: list[tuple[bytes, str]], api_key: str) -> dict:
    prompt = (
        "競艇のモーター・前検タイム表スクショ（複数枚可）から全行をJSONのみで抽出。"
        'スキーマ: {"venue":null,"rows":[{"rank_order":1,"reg_no":"","player":"","player_class":"","motor_no":38,"motor_rate2":54.3,"boat_no":36,"boat_rate2":30.2,"zenken_time":6.65}]}'
    )
    return as_dict_response(call_gemini_vision(images, prompt, api_key))


def extract_odds_from_images(images: list[tuple[bytes, str]], api_key: str) -> dict:
    prompt = (
        "競艇の3連単オッズ一覧表（行=1着枠1..6、列ブロック=2着枠、各ブロック内の4行=3着枠）から全組み合わせを抽出。"
        "「合成」「2単」は除外し、3連単倍率のみをcombo='1-2-3'形式で返すこと。"
        "必ずJSONオブジェクト（配列直返し禁止）で出力すること。"
        'スキーマ: {"venue":null,"race_no":null,"odds":[{"combo":"1-2-3","odds":9.1}]}'
    )
    res = call_gemini_vision(images, prompt, api_key)
    if isinstance(res, list):
        return {"odds": res}
    return res if isinstance(res, dict) else {"odds": []}


def apply_odds_records(records: list[dict], target_odds: dict[str, float]) -> int:
    applied = 0
    for rec in records or []:
        if not isinstance(rec, dict):
            continue
        combo = normalize_combo_key(str(rec.get("combo") or ""))
        if not combo:
            continue
        val = parse_float_safe(rec.get("odds"))
        if val is not None and val > 0:
            target_odds[combo] = val
            applied += 1
    save_persistent_store()
    return applied


def apply_boat_records(records: list[dict], target_venue: str, target_race: str, base_master: dict | None = None) -> int:
    motor_details = st.session_state.setdefault("motor_details", {})
    base_master = base_master or {}
    applied = 0
    for rec in records or []:
        if not isinstance(rec, dict):
            continue
        w_num = parse_float_safe(rec.get("waku", 0))
        w = int(w_num) if w_num is not None else 0
        if w not in range(1, 7):
            continue

        if rec.get("player"):
            p_name = norm_player_key(str(rec["player"]))
            if p_name:
                st.session_state[f"player_{target_venue}_{target_race}_{w}"] = p_name

        if rec.get("motor_no") is not None:
            m_num = parse_float_safe(rec.get("motor_no"))
            if m_num is not None:
                m_no = int(m_num)
                st.session_state[f"motor_{target_venue}_{target_race}_{w}"] = m_no
                csv_info = base_master.get((target_venue, m_no), {})
                r2 = parse_float_safe(rec.get("motor_rate2"))
                if r2 is None and csv_info.get("rate2") is not None:
                    r2 = float(csv_info["rate2"])
                existing = motor_details.get((target_venue, m_no), {})
                if r2 is not None or csv_info:
                    motor_details[(target_venue, m_no)] = {
                        **existing,
                        "motor_no": m_no,
                        "motor_rate2": r2 if r2 is not None else existing.get("motor_rate2"),
                        "best_time": csv_info.get("best_time") or existing.get("best_time", ""),
                        "motor_rank": rank_from_rate2(r2 if r2 is not None else existing.get("motor_rate2")),
                    }
                md = motor_details.get((target_venue, m_no))
                if md and rec.get("motor_rank") not in RANKS:
                    st.session_state[f"rank_{target_venue}_{target_race}_{w}"] = md.get("motor_rank", "中堅")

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
        if rec.get("ex_st") is not None and str(rec.get("ex_st")).strip() != "":
            st.session_state[f"ex_st_{target_venue}_{target_race}_{w}"] = normalize_ex_st_str(str(rec["ex_st"]))

        for field, prefix, caster in [
            ("avg_st", "st", float), ("nat_rate", "nat", float), ("weight", "weight", float),
            ("ex_time", "ex", float), ("tilt", "tilt", float), ("course", "course", int),
        ]:
            val = rec.get(field)
            if val is not None and str(val).strip() != "":
                parsed_num = parse_float_safe(val)
                if parsed_num is not None:
                    st.session_state[f"{prefix}_{target_venue}_{target_race}_{w}"] = caster(parsed_num)
        applied += 1

    save_persistent_store()
    return applied


def apply_motor_rows(rows: list[dict], target_venue: str, session_master: dict, motor_details: dict) -> int:
    applied = 0
    for r in rows or []:
        if not isinstance(r, dict):
            continue
        m_num = parse_float_safe(r.get("motor_no"))
        if m_num is None:
            continue
        m_no = int(m_num)
        r2 = parse_float_safe(r.get("motor_rate2"))
        zk = parse_float_safe(r.get("zenken_time"))
        rank_val = rank_from_rate2(r2 if r2 is not None else 35.0)
        existing = motor_details.get((target_venue, m_no), {})
        motor_details[(target_venue, m_no)] = {
            **existing,
            "motor_no": m_no,
            "motor_rate2": r2 if r2 is not None else existing.get("motor_rate2"),
            "zenken_time": zk if zk is not None else existing.get("zenken_time"),
            "motor_rank": rank_val,
            "player": norm_player_key(str(r.get("player") or existing.get("player") or "")),
        }
        session_master[(target_venue, m_no)] = {"rate2": r2 if r2 is not None else 35.0, "rank": rank_val}
        applied += 1
    save_persistent_store()
    return applied


restore_persistent_store_once()

if "pending_venue_idx" in st.session_state:
    st.session_state["ctrl_venue_idx"] = st.session_state.pop("pending_venue_idx")
if "pending_race_no" in st.session_state:
    pending_r = st.session_state.pop("pending_race_no")
    if pending_r in RACE_OPTIONS:
        st.session_state["ctrl_race_no"] = pending_r
if "pending_wind_dir" in st.session_state:
    pending_wd = st.session_state.pop("pending_wind_dir")
    if pending_wd in WIND_DIRS:
        st.session_state["ctrl_wind_dir"] = pending_wd
if "pending_wind_speed" in st.session_state:
    ws_val = parse_float_safe(st.session_state.pop("pending_wind_speed"))
    if ws_val is not None:
        st.session_state["ctrl_wind_speed"] = max(0.0, min(15.0, ws_val))

st.markdown(
    '<div class="bc-hero">'
    '<div class="bc-hero-row">'
    '<span class="bc-hero-title">🚤 ボート予想アプリ（ボーちゃん）</span>'
    '<span class="bc-hero-sub">大村CSV試験運用・前検＆体重反映</span>'
    '</div>'
    '<div class="bc-hero-desc">舟スタート展示図・本命/穴切替・カラフル買い目チップ・体重(52kg基準)＆モーター2連率連動</div>'
    '</div>',
    unsafe_allow_html=True,
)

base_master = load_motors_csv("data/motors.csv")
session_master = st.session_state.setdefault("session_motors", {})
merged_master = {**base_master, **session_master}
motor_details: dict[tuple[str, int], dict] = st.session_state.setdefault("motor_details", {})
odds_map: dict[str, dict[str, float]] = st.session_state.setdefault("odds_map", {})

venue_idx = int(st.session_state.get("ctrl_venue_idx", 23))
venue = VENUES_24[venue_idx]
race_no = st.session_state.get("ctrl_race_no", "〇R")
if race_no not in RACE_OPTIONS:
    race_no = "〇R"
wind_dir = st.session_state.get("ctrl_wind_dir", "なし")
wind_speed = float(parse_float_safe(st.session_state.get("ctrl_wind_speed")) or 2.0)
stabilizer_enabled = bool(st.session_state.get("ctrl_stabilizer", False))

tab_pred, tab_entry, tab_choku, tab_motor, tab_odds, tab_links = st.tabs([
    "🏆 予想・買い目",
    "📋 出走表取込",
    "⏱ 直前情報",
    "⚙ モーター保持",
    "💴 オッズ入力",
    "🔗 公式リンク",
])

with tab_pred:
    with st.container(border=True):
        cur_v_idx = int(st.session_state.get("ctrl_venue_idx", 23))
        cur_v_name = VENUES_24[cur_v_idx]
        with st.expander(f"開催場：{cur_v_idx+1:02d} {cur_v_name}（タップで変更）", expanded=False):
            v_cols = st.columns(4)
            for i, v_name in enumerate(VENUES_24):
                btn_type = "primary" if i == cur_v_idx else "secondary"
                if v_cols[i % 4].button(v_name, key=f"vbtn_{i}", type=btn_type, use_container_width=True):
                    st.session_state["ctrl_venue_idx"] = i
                    save_persistent_store()
                    st.rerun()

        venue_idx = int(st.session_state.get("ctrl_venue_idx", 23))
        venue = VENUES_24[venue_idx]

        cur_r = st.session_state.get("ctrl_race_no", "〇R")
        if cur_r not in RACE_OPTIONS:
            cur_r = "〇R"
        picked_r = st.pills("R", RACE_OPTIONS, default=cur_r, key=f"ctrl_race_no_pills_{venue}_{cur_r}")
        race_no = picked_r if picked_r is not None else cur_r
        st.session_state["ctrl_race_no"] = race_no

        cur_wd = st.session_state.get("ctrl_wind_dir", "なし")
        if cur_wd not in WIND_DIRS:
            cur_wd = "なし"
        picked_wd = st.pills("風向", WIND_DIRS, default=cur_wd, key=f"ctrl_wind_dir_pills_{venue}_{race_no}_{cur_wd}")
        wind_dir = picked_wd if picked_wd is not None else cur_wd
        st.session_state["ctrl_wind_dir"] = wind_dir

        c_ws, c_st = st.columns([1.5, 1.0])
        wind_speed = c_ws.number_input("風速(m)", 0.0, 15.0, step=1.0, key="ctrl_wind_speed")
        stabilizer_enabled = c_st.toggle("安定板", key="ctrl_stabilizer")

    save_persistent_store()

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

    venue_zenkens = [float(info["zenken_time"]) for (v_k, _), info in motor_details.items() if v_k == venue and info.get("zenken_time") is not None]
    venue_best_zenken = min(venue_zenkens) if venue_zenkens else None

    boats = []
    for waku in range(1, 7):
        m_no = st.session_state[f"motor_{venue}_{race_no}_{waku}"]
        md = motor_details.get((venue, m_no), {})
        master_info = merged_master.get((venue, m_no), {})
        m_rate2 = md.get("motor_rate2") if md.get("motor_rate2") is not None else master_info.get("rate2")
        m_rank = st.session_state[f"rank_{venue}_{race_no}_{waku}"]
        if md.get("zenken_time") is None and master_info.get("rank"):
            m_rank = master_info["rank"]
        boats.append({
            "waku": waku,
            "player": st.session_state[f"player_{venue}_{race_no}_{waku}"],
            "motor_no": m_no,
            "motor_rank": m_rank,
            "motor_rate2": m_rate2,
            "zenken_time": md.get("zenken_time"),
            "ex_time": st.session_state[f"ex_{venue}_{race_no}_{waku}"],
            "tilt": st.session_state[f"tilt_{venue}_{race_no}_{waku}"],
            "weight": st.session_state[f"weight_{venue}_{race_no}_{waku}"],
            "nat_rate": st.session_state[f"nat_{venue}_{race_no}_{waku}"],
            "reg_class": st.session_state[f"reg_{venue}_{race_no}_{waku}"],
            "fl_text": st.session_state[f"fl_{venue}_{race_no}_{waku}"],
            "avg_st": st.session_state[f"st_{venue}_{race_no}_{waku}"],
            "ex_st": st.session_state[f"ex_st_{venue}_{race_no}_{waku}"],
            "course": st.session_state[f"course_{venue}_{race_no}_{waku}"],
        })

    ranked = calc_scores_safe(boats, venue, wind_dir, wind_speed, True, False, stabilizer_enabled, venue_best_zenken)
    upset_prob = calc_upset_probability(ranked, venue, wind_dir, wind_speed, stabilizer_enabled)
    is_upset_zone = upset_prob >= 40.0
    race_odds = odds_map.get(f"{venue}_{race_no}", {})

    b_cls = "bc-banner-ana" if is_upset_zone else "bc-banner-honmei"
    stab_pill = '<span class="bc-pill bc-pill-yellow">安定板ON</span>' if stabilizer_enabled else ""
    zone_pill = '<span class="bc-pill bc-pill-orange">波乱注意</span>' if is_upset_zone else '<span class="bc-pill bc-pill-green">本命寄り</span>'
    st.markdown(
        f'<div class="bc-banner {b_cls}">'
        f'<div><b style="font-size:16px;">{venue} {race_no}</b> — 風向:<b>{wind_dir}</b> {wind_speed:.1f}m{stab_pill}</div>'
        f'<div><span class="bc-pill bc-pill-red">穴確率 {upset_prob:.0f}%</span>{zone_pill}</div>'
        f'</div>',
        unsafe_allow_html=True,
    )

    bet_mode = st.radio(
        "表示切替",
        ["本命", "穴表示"],
        index=1 if is_upset_zone else 0,
        horizontal=True,
        key=f"bet_mode_{venue}_{race_no}",
    )

    if bet_mode == "本命":
        pts = st.radio("点数", [4, 5, 6], index=0, horizontal=True, key=f"bet_pts_{venue}_{race_no}")
        bets, _ = build_main_bets_exact(ranked, pts)
        st.caption(f"¥{len(bets)*100:,}（赤＝本命軸 / 緑＝妙味◎ / 橙＝穴 / 黄＝注意 / 破線グレー＝安目）")
        st.markdown(render_bet_chips(bets, race_odds, "本命"), unsafe_allow_html=True)
    else:
        bets = build_upset_bets_unlimited(ranked)
        st.caption(f"穴・大穴 {len(bets)}点 / ¥{len(bets)*100:,}（橙＝穴軸 / 緑＝妙味◎ / 黄＝注意 / 破線グレー＝安目）")
        st.markdown(render_bet_chips(bets, race_odds, "穴表示"), unsafe_allow_html=True)

    forms = summarize_formations(bets)
    st.markdown(f'<div class="form-box">フォーメーション: {" ／ ".join(forms)}</div>', unsafe_allow_html=True)

    st.markdown(render_exhibition_visual(boats, wind_dir, wind_speed), unsafe_allow_html=True)

    st.markdown("#### 6艇スコア（枠色＆機力・体重カラー連動）")
    max_score = max([float(b.get("score", 1.0)) for b in ranked] + [1.0])
    for idx, b in enumerate(ranked, start=1):
        w = b["waku"]
        bg, fg = WAKU_COLORS[w], WAKU_TEXT_COLORS[w]
        r_bg, r_fg, bar_c = RANK_BADGE_STYLES.get(b.get("motor_rank", "中堅"), ("#FEF3C7", "#B45309", "#F59E0B"))
        mr = f" {b['motor_rate2']:.1f}%" if b.get("motor_rate2") is not None else ""
        zk = f" 前検{b['zenken_time']:.2f}" if b.get("zenken_time") is not None else ""
        pct = max(12, min(100, int(float(b["score"]) / max_score * 100)))

        w_val = float(b.get("weight", 52.0) or 52.0)
        if w_val >= 60.0:
            w_badge = f'<span class="bc-chip" style="background:#FFE4E6;color:#BE123C;border:1px solid #FDA4AF;">⚖ {w_val:.1f}kg(超重)</span>'
        elif w_val >= 55.0:
            w_badge = f'<span class="bc-chip" style="background:#FEF3C7;color:#92400E;">⚖ {w_val:.1f}kg</span>'
        else:
            w_badge = f'<span class="bc-chip" style="background:#F1F5F9;color:#475569;">⚖ {w_val:.1f}kg</span>'

        st.markdown(
            f'<div class="bc-boat-card">'
            f'<div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap;">'
            f'<span class="bc-waku" style="background:{bg};color:{fg};">{w}</span>'
            f'<div><b>{idx}. {b["player"]}</b> <span class="bc-chip">{b["reg_class"]}</span>'
            f'<span class="bc-chip" style="background:{r_bg};color:{r_fg};">機{b["motor_no"]}({b["motor_rank"]}{mr}{zk})</span>'
            f'<span class="bc-chip" style="background:#E0F2FE;color:#0369A1;">展{b["ex_time"]:.2f}</span>'
            f'<span class="bc-chip" style="background:#DCFCE7;color:#166534;">ST {b["ex_st"]}</span>'
            f'<span class="bc-chip" style="background:#FFEDD5;color:#9A3412;">{b["course"]}C</span>'
            f'{w_badge}</div></div>'
            f'<div class="bc-score-box">'
            f'<div class="bc-score" style="color:{bar_c};">{b["score"]:.1f}</div>'
            f'<div class="bc-score-bar"><div class="bc-score-fill" style="width:{pct}%;background:{bar_c};"></div></div>'
            f'</div></div>',
            unsafe_allow_html=True,
        )

with tab_entry:
    st.caption(f"現在の反映先目安: {venue} {race_no}（出走表にR記載があれば自動反映、不明時は 〇R）")
    if st.session_state.get("last_ocr_msg"):
        st.info(st.session_state["last_ocr_msg"])
    ocr_nonce = st.session_state.get("entry_ocr_nonce", 0)
    up_entry = st.file_uploader("出走表スクショ（1枚〜複数枚）", type=["png", "jpg", "jpeg", "webp"], accept_multiple_files=True, key=f"up_entry_{ocr_nonce}")
    if not get_gemini_api_key():
        st.text_input("Gemini APIキー", type="password", key="runtime_gemini_api_key")
    if st.button("出走表を反映", type="primary", use_container_width=True):
        api_key = get_gemini_api_key()
        if not up_entry or not api_key:
            st.warning("画像とAPIキーを確認してください。")
        else:
            try:
                with st.spinner("解析中..."):
                    parsed = extract_entry_from_images([(f.getvalue(), f.type or "image/jpeg") for f in up_entry], api_key)
                det_v = normalize_venue_name(parsed.get("venue"))
                det_r = normalize_race_no(parsed.get("race_no"))
                tv = det_v if det_v in VENUES_24 else venue
                tr = det_r if det_r in RACE_OPTIONS else "〇R"
                boats_raw = parsed.get("boats") or parsed.get("entries") or []
                cnt = apply_boat_records(boats_raw if isinstance(boats_raw, list) else [], tv, tr, base_master=base_master)
                if cnt == 0:
                    st.error(f"艇データを抽出できませんでした（検出: {tv} {tr}）。")
                else:
                    if det_v in VENUES_24:
                        st.session_state["pending_venue_idx"] = VENUES_24.index(det_v)
                    st.session_state["pending_race_no"] = tr
                    save_persistent_store()
                    st.session_state["entry_ocr_nonce"] = ocr_nonce + 1
                    st.session_state["last_ocr_msg"] = f"出走表反映: {tv} {tr}（{cnt}艇）"
                    st.rerun()
            except Exception as e:
                st.error(f"出走表OCRエラー: {e}")

with tab_choku:
    st.caption(f"反映先: {venue} {race_no} ／ 現在気象: {wind_dir} {wind_speed:.1f}m（体重基準: 52.0kg）")
    if st.session_state.get("last_choku_msg"):
        st.info(st.session_state["last_choku_msg"])
    choku_nonce = st.session_state.get("choku_ocr_nonce", 0)
    up_choku = st.file_uploader("直前情報スクショ（複数枚まとめて可）", type=["png", "jpg", "jpeg", "webp"], accept_multiple_files=True, key=f"up_choku_{choku_nonce}")
    if not get_gemini_api_key():
        st.text_input("Gemini APIキー", type="password", key="runtime_gemini_api_key")
    if st.button("直前情報を一括反映", type="primary", use_container_width=True):
        api_key = get_gemini_api_key()
        if not up_choku or not api_key:
            st.warning("画像とAPIキーを確認してください。")
        else:
            try:
                with st.spinner(f"{len(up_choku)}枚を解析中..."):
                    parsed_c = extract_chokuzen_from_images([(f.getvalue(), f.type or "image/jpeg") for f in up_choku], api_key)
                wx = parsed_c.get("weather") if isinstance(parsed_c.get("weather"), dict) else {}
                ws_val = parse_float_safe(wx.get("wind_speed"))
                clamped_ws = None
                if ws_val is not None:
                    clamped_ws = max(0.0, min(15.0, ws_val))
                    st.session_state["pending_wind_speed"] = clamped_ws
                wd_raw = str(wx.get("wind_dir") or "").strip()
                mapped_wd = wd_raw if wd_raw in WIND_DIRS else (
                    "向かい" if "向" in wd_raw else
                    "追い" if "追" in wd_raw else
                    "左横" if "左" in wd_raw else
                    "右横" if "右" in wd_raw else None
                )
                if mapped_wd is not None:
                    st.session_state["pending_wind_dir"] = mapped_wd
                boats_raw = parsed_c.get("boats") or []
                cnt = apply_boat_records(boats_raw if isinstance(boats_raw, list) else [], venue, race_no, base_master=base_master)
                if cnt == 0 and clamped_ws is None and mapped_wd is None:
                    st.error("直前情報を抽出できませんでした。")
                else:
                    save_persistent_store()
                    st.session_state["choku_ocr_nonce"] = choku_nonce + 1
                    st.session_state["last_choku_msg"] = f"直前反映: {venue} {race_no}（{cnt}艇 / 風向 {mapped_wd or wind_dir} / 風速 {clamped_ws if clamped_ws is not None else wind_speed}）"
                    st.rerun()
            except Exception as e:
                st.error(f"直前情報OCRエラー: {e}")

    for w in range(1, 7):
        bg, fg = WAKU_COLORS[w], WAKU_TEXT_COLORS[w]
        c0, c1, c2, c3, c4, c5 = st.columns([0.7, 1.0, 1.0, 0.9, 0.9, 1.0])
        c0.markdown(f'<span class="bc-waku" style="background:{bg};color:{fg};">{w}</span>', unsafe_allow_html=True)

        k_ex = f"ex_{venue}_{race_no}_{w}"
        k_tilt = f"tilt_{venue}_{race_no}_{w}"
        k_course = f"course_{venue}_{race_no}_{w}"
        k_ex_st = f"ex_st_{venue}_{race_no}_{w}"
        k_weight = f"weight_{venue}_{race_no}_{w}"

        cur_ex = max(6.40, min(7.50, float(parse_float_safe(st.session_state.get(k_ex, 6.80)) or 6.80)))
        cur_tilt = max(-0.5, min(3.0, float(parse_float_safe(st.session_state.get(k_tilt, 0.0)) or 0.0)))
        cur_course = max(1, min(6, int(parse_float_safe(st.session_state.get(k_course, w)) or w)))
        cur_ex_st = str(st.session_state.get(k_ex_st, ""))
        cur_weight = max(45.0, min(70.0, float(parse_float_safe(st.session_state.get(k_weight, 52.0)) or 52.0)))

        new_ex = c1.number_input("展示", 6.40, 7.50, value=cur_ex, step=0.01, format="%.2f", key=f"ui_{k_ex}_{choku_nonce}")
        new_tilt = c2.number_input("チルト", -0.5, 3.0, value=cur_tilt, step=0.5, format="%.1f", key=f"ui_{k_tilt}_{choku_nonce}")
        new_course = c3.number_input("進入", 1, 6, value=cur_course, step=1, key=f"ui_{k_course}_{choku_nonce}")
        new_ex_st = c4.text_input("展示ST", value=cur_ex_st, key=f"ui_{k_ex_st}_{choku_nonce}")
        new_weight = c5.number_input("体重", 45.0, 70.0, value=cur_weight, step=0.1, format="%.1f", key=f"ui_{k_weight}_{choku_nonce}")

        st.session_state[k_ex], st.session_state[k_tilt], st.session_state[k_course] = new_ex, new_tilt, new_course
        st.session_state[k_ex_st] = normalize_ex_st_str(new_ex_st)
        st.session_state[k_weight] = new_weight
    save_persistent_store()

with tab_motor:
    csv_count = sum(1 for (v_k, _) in base_master.keys() if v_k == venue)
    st.caption(f"{venue} CSVベース: {csv_count}機（前検タイム入力が最優先・削除するまで永続保存）")
    motor_nonce = st.session_state.get("motor_ocr_nonce", 0)
    up_motor = st.file_uploader("モーター・前検タイム表スクショ（複数枚可）", type=["png", "jpg", "jpeg", "webp"], accept_multiple_files=True, key=f"up_motor_{motor_nonce}")
    if not get_gemini_api_key():
        st.text_input("Gemini APIキー", type="password", key="runtime_gemini_api_key")
    if st.button("スクショからモーター反映", type="primary", use_container_width=True):
        api_key = get_gemini_api_key()
        if not up_motor or not api_key:
            st.warning("スクショとAPIキーを確認してください。")
        else:
            try:
                with st.spinner(f"{len(up_motor)}枚のモーター表を解析中..."):
                    parsed_mt = extract_motor_table_from_images([(f.getvalue(), f.type or "image/jpeg") for f in up_motor], api_key)
                det_v = normalize_venue_name(parsed_mt.get("venue")) or venue
                rows_raw = parsed_mt.get("rows") or []
                cnt = apply_motor_rows(rows_raw if isinstance(rows_raw, list) else [], det_v, session_master, motor_details)
                if cnt == 0:
                    st.error("モーター行を抽出できませんでした。")
                else:
                    st.session_state["motor_ocr_nonce"] = motor_nonce + 1
                    st.success(f"{det_v} のモーター情報を {cnt}件 保存・反映しました。")
                    st.rerun()
            except Exception as e:
                st.error(f"モーターOCRエラー: {e}")

    mot_paste = st.text_area("テキスト貼り付けでも反映可（例: 38 54.3 前検6.65）", height=80, key=f"mot_paste_{venue}")
    col_m1, col_m2 = st.columns(2)
    if col_m1.button("テキストを保存して反映", use_container_width=True):
        parsed_m = parse_motor_lines(venue, mot_paste)
        session_master.update(parsed_m)
        for (v_k, m_no), info in parsed_m.items():
            if v_k == venue:
                r2 = float(info.get("rate2", 35.0) or 35.0)
                motor_details[(venue, m_no)] = {**motor_details.get((venue, m_no), {}), "motor_no": m_no, "motor_rate2": r2, "motor_rank": rank_from_rate2(r2)}
        save_persistent_store()
        st.success(f"{venue} のモーター情報を保存しました。")
        st.rerun()
    if col_m2.button("この場のモーター情報を削除", use_container_width=True):
        for k in [k for k in list(motor_details.keys()) if k[0] == venue]:
            motor_details.pop(k, None)
        for k in [k for k in list(session_master.keys()) if k[0] == venue]:
            session_master.pop(k, None)
        save_persistent_store()
        st.info(f"{venue} のモーター情報を削除しました。")
        st.rerun()

    rows = [
        {"機No": m_no, "評価": info.get("motor_rank"), "2連率(%)": info.get("motor_rate2"), "前検": info.get("zenken_time"), "最高タイム": info.get("best_time", ""), "選手": info.get("player", "")}
        for (v_k, m_no), info in sorted(motor_details.items(), key=lambda x: x[0][1]) if v_k == venue
    ] or [
        {"機No": m_no, "評価": info.get("rank"), "2連率(%)": info.get("rate2"), "前検": None, "最高タイム": info.get("best_time", ""), "選手": ""}
        for (v_k, m_no), info in sorted(base_master.items(), key=lambda x: x[0][1]) if v_k == venue
    ]
    if rows:
        st.dataframe(pd.DataFrame(rows), hide_index=True, use_container_width=True)

with tab_odds:
    odds_key = f"{venue}_{race_no}"
    st.caption(f"{venue} {race_no} の3連単オッズを締切直前スクショOCRまたはテキストで反映します。")
    odds_nonce = st.session_state.get("odds_ocr_nonce", 0)
    up_odds = st.file_uploader("オッズ表スクショ（複数枚可）", type=["png", "jpg", "jpeg", "webp"], accept_multiple_files=True, key=f"up_odds_{odds_nonce}")
    if not get_gemini_api_key():
        st.text_input("Gemini APIキー", type="password", key="runtime_gemini_api_key")
    if st.button("スクショからオッズ反映", type="primary", use_container_width=True):
        api_key = get_gemini_api_key()
        if not up_odds or not api_key:
            st.warning("オッズスクショとAPIキーを確認してください。")
        else:
            try:
                with st.spinner(f"{len(up_odds)}枚のオッズ表を解析中..."):
                    parsed_odds = extract_odds_from_images([(f.getvalue(), f.type or "image/jpeg") for f in up_odds], api_key)
                if isinstance(parsed_odds, list):
                    odds_records = parsed_odds
                elif isinstance(parsed_odds, dict):
                    odds_records = parsed_odds.get("odds") or parsed_odds.get("items") or []
                else:
                    odds_records = []
                target_odds = odds_map.setdefault(odds_key, {})
                cnt = apply_odds_records(odds_records if isinstance(odds_records, list) else [], target_odds)
                if cnt == 0:
                    st.error("オッズを抽出できませんでした。")
                else:
                    st.session_state["odds_ocr_nonce"] = odds_nonce + 1
                    st.success(f"{venue} {race_no} に {cnt}点のオッズを反映しました。")
                    st.rerun()
            except Exception as e:
                st.error(f"オッズOCRエラー: {e}")

    existing_odds = odds_map.get(odds_key, {})
    default_txt = "\n".join(f"{k} {v}" for k, v in sorted(existing_odds.items()))
    odds_paste = st.text_area("テキスト貼り付けでも反映可（例: 1-2-3 3.0 / 1-3-4 15.2）", value=default_txt, height=130, key=f"odds_paste_{odds_key}")
    c_o1, c_o2 = st.columns(2)
    if c_o1.button("テキストのオッズを反映", use_container_width=True):
        odds_map[odds_key] = parse_odds_lines(odds_paste)
        save_persistent_store()
        st.success(f"{len(odds_map[odds_key])}点のオッズを反映しました。")
        st.rerun()
    if c_o2.button("このRのオッズを削除", use_container_width=True):
        odds_map.pop(odds_key, None)
        save_persistent_store()
        st.info("オッズを削除しました。")
        st.rerun()

with tab_links:
    JST = timezone(timedelta(hours=9))
    today_hd = datetime.now(JST).strftime("%Y%m%d")
    cur_info = VENUE_LINKS[venue]
    r_num = int(race_no.replace("R", "")) if race_no.endswith("R") and race_no[:-1].isdigit() else 1
    st.link_button("📋 公式 出走表", f"https://www.boatrace.jp/owpc/pc/race/racelist?rno={r_num}&jcd={cur_info['code']}&hd={today_hd}", use_container_width=True, type="primary")
    st.link_button("⏱ 公式 直前情報", f"https://www.boatrace.jp/owpc/pc/race/beforeinfo?rno={r_num}&jcd={cur_info['code']}&hd={today_hd}", use_container_width=True)
    st.link_button("🏠 場 公式HP", cur_info["top"], use_container_width=True)
