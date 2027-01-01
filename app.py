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
        judge_race_type as _logic_judge_race_type,
        parse_ex_st_value as _logic_parse_ex_st_value,
        suggest_scenario as _logic_suggest_scenario,
    )
except Exception:
    _logic_calc_scores = None
    _logic_judge_race_type = None
    _logic_parse_ex_st_value = None
    _logic_suggest_scenario = None

try:
    from motor_master import (
        extract_text_from_pdf,
        infer_motor_rank,
        parse_chokuzen_text,
        parse_entry_lines,
        parse_motor_lines,
    )
except Exception:
    def extract_text_from_pdf(_: bytes) -> str:
        return ""
    def infer_motor_rank(info: dict | None) -> str:
        if not info:
            return "中堅"
        r2 = float(info.get("rate2", 35.0) or 35.0)
        return "上位" if r2 >= 40.0 else ("下位" if r2 < 30.0 else "中堅")
    def parse_chokuzen_text(_: str) -> list[dict]:
        return []
    def parse_entry_lines(_: str) -> list[dict]:
        return []
    def parse_motor_lines(_: str, __: str) -> dict:
        return {}

st.set_page_config(
    page_title="ボート予想アプリ（ボーちゃん）",
    page_icon="🚤",
    layout="wide",
)

STORE_PATH = Path(".teimemo_store.json")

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
    .stApp { background: #F8FAFC; }
    .kb-hero { background: #0C4A6E; color: #fff; padding: 14px 18px; border-radius: 12px; margin-bottom: 10px; }
    .kb-hero-title-row { display: flex; align-items: baseline; flex-wrap: wrap; gap: 10px; }
    .kb-hero-title { font-size: 20px; font-weight: 900; margin: 0; }
    .kb-hero-sub { font-size: 11px; font-weight: 600; color: #7DD3FC; }
    .kb-hero-desc { margin: 2px 0 0 0; font-size: 12px; color: #BAE6FD; }
    .kb-banner { border-radius: 10px; padding: 10px 14px; margin-bottom: 10px; border: 1px solid #CBD5E1; background: #FFFFFF; }
    .kb-banner-ana { border-left: 6px solid #E11D48; background: #FFF1F2; }
    .kb-banner-honmei { border-left: 6px solid #0284C7; background: #F0F9FF; }
    .kb-boat-card { background: #fff; border: 1px solid #CBD5E1; border-radius: 10px; padding: 8px 10px; margin-bottom: 6px; display: flex; justify-content: space-between; align-items: center; gap: 8px; }
    .kb-waku { display: inline-flex; align-items: center; justify-content: center; width: 32px; height: 32px; border-radius: 8px; font-weight: 900; font-size: 14px; border: 1.5px solid #0F172A; flex-shrink: 0; }
    .kb-chip { display: inline-block; background: #F1F5F9; color: #334155; border-radius: 6px; padding: 1px 6px; font-size: 11px; font-weight: 600; margin-right: 4px; margin-top: 2px; }
    .kb-score { font-size: 18px; font-weight: 900; color: #0C4A6E; text-align: right; white-space: nowrap; }
    .bet-chip-wrap { display: flex; flex-wrap: wrap; gap: 6px; margin: 8px 0 6px 0; }
    .bet-chip { display: inline-flex; align-items: baseline; gap: 4px; padding: 5px 10px; border-radius: 8px; font-size: 14px; font-weight: 900; background: #FFFFFF; border: 2px solid #0F172A; color: #0F172A; }
    .bet-chip-strong { border-color: #0284C7; background: #F0F9FF; color: #0C4A6E; }
    .bet-chip-value { border-color: #0D9488; background: #F0FDFA; color: #115E59; }
    .bet-chip-low { border-style: dashed; border-color: #94A3B8; background: #F1F5F9; color: #64748B; opacity: 0.78; }
    .bet-odds { font-size: 11px; font-weight: 700; opacity: 0.85; }
    .form-box { background: #F1F5F9; border: 1px solid #CBD5E1; border-radius: 8px; padding: 6px 10px; font-size: 13px; font-weight: 800; color: #0F172A; margin-bottom: 10px; }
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


def build_teimemo_race_list(records: list[dict]) -> list[dict]:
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
            "name": norm_player_key(str(b.get("player") or b.get("name") or b.get("racer_name") or "")),
            "branch": str(b.get("branch") or "").strip(),
            "klass": klass,
        })
    return race_list


def build_teimemo_export_payload(venue: str, race_no: str, wind_dir: str, wind_speed: float, stabilizer_enabled: bool) -> dict:
    boats_export = []
    for w in range(1, 7):
        boats_export.append({
            "waku": w,
            "player": st.session_state.get(f"player_{venue}_{race_no}_{w}", ""),
            "reg_class": st.session_state.get(f"reg_{venue}_{race_no}_{w}", ""),
            "motor_no": st.session_state.get(f"motor_{venue}_{race_no}_{w}"),
            "ex_time": st.session_state.get(f"ex_{venue}_{race_no}_{w}"),
            "tilt": st.session_state.get(f"tilt_{venue}_{race_no}_{w}"),
            "course": st.session_state.get(f"course_{venue}_{race_no}_{w}", w),
            "ex_st": st.session_state.get(f"ex_st_{venue}_{race_no}_{w}", ""),
            "weight": st.session_state.get(f"weight_{venue}_{race_no}_{w}"),
        })
    return {
        "venue": venue,
        "venue_code": VENUE_LINKS.get(venue, {}).get("code", ""),
        "race_no": race_no,
        "weather": {
            "wind_dir": wind_dir,
            "wind_speed": wind_speed,
            "stabilizer": stabilizer_enabled,
        },
        "current_race": st.session_state.get("current_race", []),
        "boats": boats_export,
    }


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
        race_entries = {}
        for k, v in st.session_state.items():
            if isinstance(k, str) and k.startswith((
                "player_", "motor_", "rank_", "style_", "ex_", "tilt_",
                "weight_", "nat_", "series_", "reg_", "fl_", "st_", "ex_st_", "course_", "wx_meta_"
            )):
                race_entries[k] = v

        payload = {
            "venue_idx": st.session_state.get("ctrl_venue_idx", 23),
            "race_no": st.session_state.get("ctrl_race_no", "〇R"),
            "wind_dir": st.session_state.get("ctrl_wind_dir", "なし"),
            "wind_speed": st.session_state.get("ctrl_wind_speed", 2.0),
            "stabilizer": st.session_state.get("ctrl_stabilizer", False),
            "current_race": st.session_state.get("current_race", []),
            "motor_details": motor_details_serial,
            "session_motors": session_motors_serial,
            "player_memos": st.session_state.get("player_memos", {}),
            "motor_memos": st.session_state.get("motor_memos", {}),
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
    if data.get("current_race"):
        st.session_state.setdefault("current_race", data["current_race"])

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

    st.session_state.setdefault("player_memos", dict(data.get("player_memos") or {}))
    st.session_state.setdefault("motor_memos", dict(data.get("motor_memos") or {}))
    st.session_state.setdefault("odds_map", dict(data.get("odds_map") or {}))

    for k, v in (data.get("race_entries") or {}).items():
        st.session_state.setdefault(k, v)


def optimize_image_for_api(raw_bytes: bytes, mime_type: str) -> tuple[bytes, str]:
    if Image is None:
        return raw_bytes, mime_type or "image/jpeg"
    try:
        img = Image.open(io.BytesIO(raw_bytes))
        img = img.convert("RGB")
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
        item["score"] = round(max(1.0, score), 2)
        scored.append(item)

    scored.sort(key=lambda x: x["score"], reverse=True)
    return scored


def calc_scores_safe(boats, venue, wind_dir, wind_speed, bio_enabled, f_penalty_enabled, stabilizer_enabled, best_zenken):
    if stabilizer_enabled or _logic_calc_scores is None:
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
    top = [int(b["waku"]) for b in ranked[:4]]
    if len(top) < 4:
        top = [1, 2, 3, 4]
    w1, w2, w3, w4 = top[0], top[1], top[2], top[3]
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
        if a not in grouped:
            grouped[a] = (set(), set())
        grouped[a][0].add(b)
        grouped[a][1].add(c)
    lines = []
    for a in sorted(grouped.keys()):
        s2 = "".join(map(str, sorted(grouped[a][0])))
        s3 = "".join(map(str, sorted(grouped[a][1])))
        lines.append(f"{a}-{s2}-{s3}")
    return lines


def evaluate_bet_chip_style(combo: str, idx: int, total_bets: int, race_odds: dict[str, float]) -> tuple[str, str]:
    odds = race_odds.get(combo)
    if odds is None:
        return ("bet-chip-strong" if idx == 0 else "bet-chip", "")

    all_vals = [v for v in race_odds.values() if isinstance(v, (int, float)) and v > 0]
    min_odds = min(all_vals) if all_vals else odds

    is_too_cheap = (odds <= 4.5 and total_bets >= 4 and (min_odds == odds or odds <= min_odds * 1.25))
    if is_too_cheap and idx == 0:
        return ("bet-chip-low", f"{odds:.1f}")
    if odds <= 3.5 and idx > 0:
        return ("bet-chip-low", f"{odds:.1f}")
    if odds >= 12.0 and idx <= 3:
        return ("bet-chip-value", f"{odds:.1f}")
    return ("bet-chip-strong" if idx == 0 else "bet-chip", f"{odds:.1f}")


def render_bet_chips(bets: list[str], race_odds: dict[str, float]) -> str:
    chips = []
    for idx, combo in enumerate(bets):
        css_cls, odds_txt = evaluate_bet_chip_style(combo, idx, len(bets), race_odds)
        odds_html = f'<span class="bet-odds">{odds_txt}</span>' if odds_txt else ""
        chips.append(f'<span class="bet-chip {css_cls}">{combo}{odds_html}</span>')
    return f'<div class="bet-chip-wrap">{"".join(chips)}</div>'


def get_gemini_api_key() -> str:
    try:
        key = st.secrets.get("GEMINI_API_KEY", "")
        if key:
            return str(key).strip()
    except Exception:
        pass
    return str(st.session_state.get("runtime_gemini_api_key", "")).strip()


@st.cache_data(show_spinner=False, ttl=3600)
def cached_gemini_vision(images_digest: str, images_payload: tuple[tuple[bytes, str], ...], prompt_text: str, api_key: str) -> dict:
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


def call_gemini_vision(images: list[tuple[bytes, str]], prompt_text: str, api_key: str) -> dict:
    opt_tuple = tuple(optimize_image_for_api(b, m) for b, m in images)
    h = hashlib.sha256(prompt_text.encode("utf-8"))
    for b, _ in opt_tuple:
        h.update(b)
    return cached_gemini_vision(h.hexdigest(), opt_tuple, prompt_text, api_key)


def extract_entry_from_images(images: list[tuple[bytes, str]], api_key: str) -> dict:
    prompt = (
        "競艇の出走表スクショから1〜6号艇をJSONのみで抽出。Rが不明ならnull。"
        'スキーマ: {"venue":null,"race_no":null,"boats":[{"waku":1,"player":"","reg_class":"","fl_text":"","avg_st":0.16,"nat_rate":6.92,"motor_no":45,"motor_rate2":41.44,"series_results":""}]}'
    )
    return call_gemini_vision(images, prompt, api_key)


def extract_chokuzen_from_images(images: list[tuple[bytes, str]], api_key: str) -> dict:
    prompt = (
        "競艇の直前情報・展示情報・基本情報スクショ（複数枚可）から気象と1〜6号艇をJSONのみで抽出。"
        "展示情報・水面気象情報の画像を優先。"
        "wind_speedは単位なしの数値のみ（例: 5）。"
        "wind_dirは水面気象情報の矢印で判定（START線に向かう右向き矢印=向かい、左向き=追い、上=左横、下=右横、不明ならnull）。"
        "展示タイム(ex_time)は数値（例: 7.06）、展示ST(ex_st)は文字列（例: .07 や F.05）。"
        'スキーマ: {"weather":{"time_label":null,"wind_dir":null,"wind_speed":null,"air_temp":null,"weather":null,"water_temp":null,"wave_height":null},'
        '"boats":[{"waku":1,"weight":52.1,"ex_time":7.06,"tilt":0.0,"course":1,"ex_st":".07"}]}'
    )
    return call_gemini_vision(images, prompt, api_key)


def extract_motor_table_from_images(images: list[tuple[bytes, str]], api_key: str) -> dict:
    prompt = (
        "競艇のモーター・前検タイム表スクショ（複数枚可）から全行をJSONのみで抽出。"
        'スキーマ: {"venue":null,"rows":[{"rank_order":1,"reg_no":"","player":"","player_class":"","motor_no":38,"motor_rate2":54.3,"boat_no":36,"boat_rate2":30.2,"zenken_time":6.65}]}'
    )
    return call_gemini_vision(images, prompt, api_key)


def extract_odds_from_images(images: list[tuple[bytes, str]], api_key: str) -> dict:
    prompt = (
        "競艇の3連単オッズ表スクショ（複数枚可）から買い目とオッズ倍率をJSONのみで抽出。"
        'スキーマ: {"venue":null,"race_no":null,"odds":[{"combo":"1-2-3","odds":3.0}]}'
    )
    return call_gemini_vision(images, prompt, api_key)


def apply_odds_records(records: list[dict], target_odds: dict[str, float]) -> int:
    applied = 0
    for rec in records or []:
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
    player_memos = st.session_state.setdefault("player_memos", {})
    motor_memos = st.session_state.setdefault("motor_memos", {})
    motor_details = st.session_state.setdefault("motor_details", {})
    base_master = base_master or {}
    applied = 0
    for rec in records or []:
        w_num = parse_float_safe(rec.get("waku", 0))
        w = int(w_num) if w_num is not None else 0
        if w not in range(1, 7):
            continue

        if rec.get("player"):
            p_name = norm_player_key(str(rec["player"]))
            if p_name:
                st.session_state[f"player_{target_venue}_{target_race}_{w}"] = p_name
                if rec.get("player_memo"):
                    player_memos[p_name] = str(rec["player_memo"]).strip()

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
                if rec.get("motor_memo"):
                    motor_memos[f"{target_venue}_{m_no}"] = str(rec["motor_memo"]).strip()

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

    sync_boats = []
    for w in range(1, 7):
        sync_boats.append({
            "waku": w,
            "player": st.session_state.get(f"player_{target_venue}_{target_race}_{w}", ""),
            "reg_class": st.session_state.get(f"reg_{target_venue}_{target_race}_{w}", ""),
        })
    st.session_state["current_race"] = build_teimemo_race_list(sync_boats)
    save_persistent_store()
    return applied


def apply_motor_rows(rows: list[dict], target_venue: str, session_master: dict, motor_details: dict) -> int:
    applied = 0
    for r in rows or []:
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
        session_master[(target_venue, m_no)] = {
            "rate2": r2 if r2 is not None else 35.0,
            "rank": rank_val,
        }
        applied += 1
    save_persistent_store()
    return applied


restore_persistent_store_once()

# ウィジェット生成前に pending_* を反映して Streamlit の State 競合を防ぐ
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
    '<div class="kb-hero">'
    '<div class="kb-hero-title-row">'
    '<span class="kb-hero-title">ボート予想アプリ（ボーちゃん）</span>'
    '<span class="kb-hero-sub">艇メモ（大村CSV試験運用・前検優先版）</span>'
    '</div>'
    '<div class="kb-hero-desc">長期2連率CSV＋前検タイム最優先・直前/艇メモJSON連携</div>'
    '</div>',
    unsafe_allow_html=True,
)

base_master = load_motors_csv("data/motors.csv")
session_master = st.session_state.setdefault("session_motors", {})
merged_master = {**base_master, **session_master}
motor_details: dict[tuple[str, int], dict] = st.session_state.setdefault("motor_details", {})
player_memos: dict[str, str] = st.session_state.setdefault("player_memos", {})
motor_memos: dict[str, str] = st.session_state.setdefault("motor_memos", {})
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
        picked_r = st.pills(
            "R",
            RACE_OPTIONS,
            default=cur_r,
            key=f"ctrl_race_no_pills_{venue}_{cur_r}",
        )
        race_no = picked_r if picked_r is not None else cur_r
        st.session_state["ctrl_race_no"] = race_no

        cur_wd = st.session_state.get("ctrl_wind_dir", "なし")
        if cur_wd not in WIND_DIRS:
            cur_wd = "なし"
        picked_wd = st.pills(
            "風向",
            WIND_DIRS,
            default=cur_wd,
            key=f"ctrl_wind_dir_pills_{venue}_{race_no}_{cur_wd}",
        )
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

    if not st.session_state.get("current_race"):
        st.session_state["current_race"] = build_teimemo_race_list([
            {"waku": w, "player": st.session_state[f"player_{venue}_{race_no}_{w}"], "reg_class": st.session_state[f"reg_{venue}_{race_no}_{w}"]}
            for w in range(1, 7)
        ])

    venue_zenkens = [float(info["zenken_time"]) for (v_k, _), info in motor_details.items() if v_k == venue and info.get("zenken_time") is not None]
    venue_best_zenken = min(venue_zenkens) if venue_zenkens else None

    boats = []
    for waku in range(1, 7):
        p_name = st.session_state[f"player_{venue}_{race_no}_{waku}"]
        m_no = st.session_state[f"motor_{venue}_{race_no}_{waku}"]
        md = motor_details.get((venue, m_no), {})
        master_info = merged_master.get((venue, m_no), {})
        m_rate2 = md.get("motor_rate2")
        if m_rate2 is None and master_info:
            m_rate2 = master_info.get("rate2")
        m_rank = st.session_state[f"rank_{venue}_{race_no}_{waku}"]
        if md.get("zenken_time") is None and master_info.get("rank"):
            m_rank = master_info["rank"]
        boats.append({
            "waku": waku,
            "player": p_name,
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

    b_cls = "kb-banner-ana" if is_upset_zone else "kb-banner-honmei"
    stab_txt = " ・ 安定板ON(1〜3C有利)" if stabilizer_enabled else ""
    st.markdown(
        f'<div class="kb-banner {b_cls}"><b>{venue} {race_no}</b> — 風向:{wind_dir} {wind_speed:.1f}m / 穴確率 {upset_prob:.0f}%{stab_txt}</div>',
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
        st.caption(f"¥{len(bets)*100:,}（破線グレー＝オッズ安めで勝負度↓ / 緑枠＝妙味◎）")
        st.markdown(render_bet_chips(bets, race_odds), unsafe_allow_html=True)
        forms = summarize_formations(bets)
        st.markdown(
            f'<div class="form-box">フォーメーション: {" ／ ".join(forms)}</div>',
            unsafe_allow_html=True,
        )
    else:
        ana_bets = build_upset_bets_unlimited(ranked)
        st.caption(f"穴・大穴 {len(ana_bets)}点 / ¥{len(ana_bets)*100:,}")
        st.markdown(render_bet_chips(ana_bets, race_odds), unsafe_allow_html=True)
        forms = summarize_formations(ana_bets)
        st.markdown(
            f'<div class="form-box">フォーメーション: {" ／ ".join(forms)}</div>',
            unsafe_allow_html=True,
        )

    st.markdown("#### 6艇スコア（枠色連動）")
    for idx, b in enumerate(ranked, start=1):
        w = b["waku"]
        bg, fg = WAKU_COLORS[w], WAKU_TEXT_COLORS[w]
        mr = f" {b['motor_rate2']:.1f}%" if b.get("motor_rate2") is not None else ""
        zk = f" 前検{b['zenken_time']:.2f}" if b.get("zenken_time") is not None else ""
        st.markdown(
            f'<div class="kb-boat-card"><div style="display:flex;align-items:center;gap:10px;">'
            f'<span class="kb-waku" style="background:{bg};color:{fg};">{w}</span>'
            f'<div><b>{idx}. {b["player"]}</b> <span class="kb-chip">{b["reg_class"]}</span>'
            f'<span class="kb-chip">機{b["motor_no"]}({b["motor_rank"]}{mr}{zk})</span>'
            f'<span class="kb-chip">展{b["ex_time"]:.2f}</span><span class="kb-chip">ST {b["ex_st"]}</span></div></div>'
            f'<div class="kb-score">{b["score"]:.1f}</div></div>',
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
                boats_raw = parsed.get("boats") or []
                cnt = apply_boat_records(boats_raw, tv, tr, base_master=base_master)
                if cnt == 0:
                    st.error(f"艇データを抽出できませんでした（検出: {tv} {tr}）。別の画像かAPIキーを確認してください。")
                else:
                    if det_v in VENUES_24:
                        v_idx = VENUES_24.index(det_v)
                        st.session_state["pending_venue_idx"] = v_idx
                    st.session_state["pending_race_no"] = tr
                    save_persistent_store()
                    st.session_state["entry_ocr_nonce"] = ocr_nonce + 1
                    st.session_state["last_ocr_msg"] = f"出走表反映: {tv} {tr}（{cnt}艇）"
                    st.rerun()
            except Exception as e:
                st.error(f"出走表OCRエラー: {e}")

with tab_choku:
    st.caption(f"反映先: {venue} {race_no} ／ 現在気象: {wind_dir} {wind_speed:.1f}m")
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
                wx = parsed_c.get("weather") or {}
                ws_val = parse_float_safe(wx.get("wind_speed"))
                clamped_ws = None
                if ws_val is not None:
                    clamped_ws = max(0.0, min(15.0, ws_val))
                    st.session_state["pending_wind_speed"] = clamped_ws
                wd_raw = str(wx.get("wind_dir") or "").strip()
                mapped_wd = None
                if wd_raw in WIND_DIRS:
                    mapped_wd = wd_raw
                elif "向" in wd_raw:
                    mapped_wd = "向かい"
                elif "追" in wd_raw:
                    mapped_wd = "追い"
                elif "左" in wd_raw:
                    mapped_wd = "左横"
                elif "右" in wd_raw:
                    mapped_wd = "右横"
                if mapped_wd is not None:
                    st.session_state["pending_wind_dir"] = mapped_wd
                boats_raw = parsed_c.get("boats") or []
                cnt = apply_boat_records(boats_raw, venue, race_no, base_master=base_master)
                if cnt == 0 and clamped_ws is None and mapped_wd is None:
                    st.error("直前情報を抽出できませんでした。画像枚数や画質を確認してください。")
                else:
                    save_persistent_store()
                    st.session_state["choku_ocr_nonce"] = choku_nonce + 1
                    st.session_state["last_choku_msg"] = f"直前反映: {venue} {race_no}（{cnt}艇 / 風向 {mapped_wd or wind_dir} / 風速 {clamped_ws if clamped_ws is not None else wind_speed}）"
                    st.rerun()
            except Exception as e:
                st.error(f"直前情報OCRエラー: {e}")

    for w in range(1, 7):
        bg, fg = WAKU_COLORS[w], WAKU_TEXT_COLORS[w]
        c0, c1, c2, c3, c4 = st.columns([0.9, 1.0, 1.0, 0.9, 1.1])
        c0.markdown(f'<span class="kb-waku" style="background:{bg};color:{fg};">{w}</span>', unsafe_allow_html=True)

        k_ex = f"ex_{venue}_{race_no}_{w}"
        k_tilt = f"tilt_{venue}_{race_no}_{w}"
        k_course = f"course_{venue}_{race_no}_{w}"
        k_ex_st = f"ex_st_{venue}_{race_no}_{w}"

        cur_ex = max(6.40, min(7.50, float(parse_float_safe(st.session_state.get(k_ex, 6.80)) or 6.80)))
        cur_tilt = max(-0.5, min(3.0, float(parse_float_safe(st.session_state.get(k_tilt, 0.0)) or 0.0)))
        cur_course = max(1, min(6, int(parse_float_safe(st.session_state.get(k_course, w)) or w)))
        cur_ex_st = str(st.session_state.get(k_ex_st, ""))

        new_ex = c1.number_input("展示", 6.40, 7.50, value=cur_ex, step=0.01, format="%.2f", key=f"ui_{k_ex}_{choku_nonce}")
        new_tilt = c2.number_input("チルト", -0.5, 3.0, value=cur_tilt, step=0.5, format="%.1f", key=f"ui_{k_tilt}_{choku_nonce}")
        new_course = c3.number_input("進入", 1, 6, value=cur_course, step=1, key=f"ui_{k_course}_{choku_nonce}")
        new_ex_st = c4.text_input("展示ST", value=cur_ex_st, key=f"ui_{k_ex_st}_{choku_nonce}")

        st.session_state[k_ex] = new_ex
        st.session_state[k_tilt] = new_tilt
        st.session_state[k_course] = new_course
        st.session_state[k_ex_st] = normalize_ex_st_str(new_ex_st)
    save_persistent_store()

    with st.expander("艇メモ連携JSON（確認・書出）", expanded=False):
        export_obj = build_teimemo_export_payload(venue, race_no, wind_dir, wind_speed, stabilizer_enabled)
        export_json = json.dumps(export_obj, ensure_ascii=False, indent=2)
        st.download_button(
            "連携JSONをダウンロード",
            data=export_json.encode("utf-8"),
            file_name=f"teimemo_{venue}_{race_no}.json",
            mime="application/json",
            use_container_width=True,
        )
        st.code(export_json, language="json")

with tab_motor:
    csv_count = sum(1 for (v_k, _) in base_master.keys() if v_k == venue)
    st.caption(f"{venue} CSVベース: {csv_count}機（前検タイム入力が最優先・削除するまで永続保存）")
    motor_nonce = st.session_state.get("motor_ocr_nonce", 0)
    up_motor = st.file_uploader(
        "モーター・前検タイム表スクショ（複数枚可）",
        type=["png", "jpg", "jpeg", "webp"],
        accept_multiple_files=True,
        key=f"up_motor_{motor_nonce}",
    )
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
                cnt = apply_motor_rows(parsed_mt.get("rows") or [], det_v, session_master, motor_details)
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
                motor_details[(venue, m_no)] = {
                    **motor_details.get((venue, m_no), {}),
                    "motor_no": m_no,
                    "motor_rate2": r2,
                    "motor_rank": rank_from_rate2(r2),
                }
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
        {
            "機No": m_no,
            "評価": info.get("motor_rank"),
            "2連率(%)": info.get("motor_rate2"),
            "前検": info.get("zenken_time"),
            "最高タイム": info.get("best_time", ""),
            "選手": info.get("player", ""),
        }
        for (v_k, m_no), info in sorted(motor_details.items(), key=lambda x: x[0][1])
        if v_k == venue
    ]
    if not rows and csv_count > 0:
        rows = [
            {
                "機No": m_no,
                "評価": info.get("rank"),
                "2連率(%)": info.get("rate2"),
                "前検": None,
                "最高タイム": info.get("best_time", ""),
                "選手": "",
            }
            for (v_k, m_no), info in sorted(base_master.items(), key=lambda x: x[0][1])
            if v_k == venue
        ]
    if rows:
        st.dataframe(pd.DataFrame(rows), hide_index=True, use_container_width=True)

with tab_odds:
    odds_key = f"{venue}_{race_no}"
    st.caption(f"{venue} {race_no} の3連単オッズを締切直前スクショOCRまたはテキストで反映します。")
    odds_nonce = st.session_state.get("odds_ocr_nonce", 0)
    up_odds = st.file_uploader(
        "オッズ表スクショ（複数枚可）",
        type=["png", "jpg", "jpeg", "webp"],
        accept_multiple_files=True,
        key=f"up_odds_{odds_nonce}",
    )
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
                target_odds = odds_map.setdefault(odds_key, {})
                cnt = apply_odds_records(parsed_odds.get("odds") or [], target_odds)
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
        parsed_o = parse_odds_lines(odds_paste)
        odds_map[odds_key] = parsed_o
        save_persistent_store()
        st.success(f"{len(parsed_o)}点のオッズを反映しました。")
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
