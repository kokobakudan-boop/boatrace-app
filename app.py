import pandas as pd
import streamlit as st
from logic import (
    calc_scores,
    judge_race_type,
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

RANKS = ["上位", "中堅", "下位"]
STYLES = ["逃げ", "差し", "まくり差し", "まくり"]

DEFAULTS = [
    (1, "中澤和志", 31, "逃げ", 6.77, -0.5, 52.0, 6.77, "1-1-1-1-3-1-4-1", "3952/A1", "F0/L0", 0.14),
    (2, "間野兼礼", 73, "差し", 6.78, -0.5, 52.2, 4.79, "3-1-3-1-2-6-1", "4731/B1", "F0/L0", 0.16),
    (3, "宮崎心之介", 36, "まくり差し", 6.79, 0.0, 52.0, 6.16, "2-3-1-4-3-4-1", "5368/B1", "F1/L0", 0.17),
    (4, "一瀬明", 64, "まくり", 6.86, -0.5, 52.0, 6.06, "1-3-4-1-2-5-3-2", "3641/A1", "F0/L0", 0.17),
    (5, "藤田俊祐", 50, "まくり", 6.64, 0.0, 52.0, 5.87, "4-4-1-1-1-3-2", "5226/B1", "F0/L0", 0.16),
    (6, "加藤翔馬", 51, "差し", 6.88, -0.5, 56.2, 6.37, "3-2-3-2-2-2-2-2", "4857/A1", "F1/L0", 0.16),
]

st.markdown(
    """
    <style>
    .stApp {
        background: linear-gradient(180deg, #E0F2FE 0%, #F1F5F9 260px, #F8FAFC 100%);
    }
    .kb-hero {
        background: linear-gradient(125deg, #082F49 0%, #0C4A6E 45%, #0284C7 100%);
        color: #FFFFFF;
        padding: 20px 24px;
        border-radius: 18px;
        margin-bottom: 16px;
        box-shadow: 0 10px 28px rgba(8, 47, 73, 0.18);
    }
    .kb-hero-tag {
        display: inline-block;
        background: rgba(255, 255, 255, 0.18);
        border: 1px solid rgba(255, 255, 255, 0.3);
        padding: 3px 10px;
        border-radius: 999px;
        font-size: 11px;
        font-weight: 800;
        letter-spacing: 0.06em;
        margin-bottom: 8px;
    }
    .kb-hero-title {
        font-size: 27px;
        font-weight: 900;
        margin: 0;
    }
    .kb-hero-desc {
        margin: 6px 0 0 0;
        font-size: 13px;
        color: #BAE6FD;
    }
    .kb-card {
        background: #FFFFFF;
        border: 1px solid #CBD5E1;
        border-radius: 14px;
        padding: 16px 18px;
        margin-bottom: 12px;
        box-shadow: 0 4px 14px rgba(15, 23, 42, 0.05);
    }
    .kb-honmei {
        background: linear-gradient(90deg, #ECFDF5 0%, #E0F2FE 100%);
        border: 1px solid #7DD3FC;
        border-left: 7px solid #0284C7;
        border-radius: 14px;
        padding: 14px 18px;
        margin-bottom: 12px;
    }
    .kb-ana {
        background: linear-gradient(90deg, #FFF1F2 0%, #FEF3C7 100%);
        border: 1px solid #FDA4AF;
        border-left: 7px solid #E11D48;
        border-radius: 14px;
        padding: 14px 18px;
        margin-bottom: 12px;
    }
    .kb-badge {
        display: inline-block;
        padding: 3px 10px;
        border-radius: 999px;
        font-size: 12px;
        font-weight: 800;
        margin-right: 8px;
    }
    .kb-b-honmei { background: #0284C7; color: #FFFFFF; }
    .kb-b-ana { background: #E11D48; color: #FFFFFF; }
    .kb-f-alert {
        display: inline-block;
        background: #FEE2E2;
        color: #B91C1C;
        border: 1px solid #FCA5A5;
        border-radius: 6px;
        padding: 1px 7px;
        font-size: 11px;
        font-weight: 800;
        margin-left: 6px;
    }
    .kb-top-ex {
        background: #DCFCE7;
        color: #166534;
        border-radius: 5px;
        padding: 1px 6px;
        font-size: 10px;
        font-weight: 800;
        margin-left: 4px;
    }
    .kb-memo-player {
        display: inline-block;
        background: #FEF9C3;
        color: #854D0E;
        border: 1px solid #FDE047;
        border-radius: 6px;
        padding: 1px 7px;
        font-size: 11px;
        font-weight: 700;
        margin-right: 5px;
        margin-top: 4px;
    }
    .kb-memo-motor {
        display: inline-block;
        background: #E0E7FF;
        color: #3730A3;
        border: 1px solid #A5B4FC;
        border-radius: 6px;
        padding: 1px 7px;
        font-size: 11px;
        font-weight: 700;
        margin-right: 5px;
        margin-top: 4px;
    }
    .kb-waku {
