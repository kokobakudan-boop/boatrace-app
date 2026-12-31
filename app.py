import re
import pandas as pd
import streamlit as st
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

WIND_DIRS = ["なし", "向かい", "追い", "左横", "右横"]
RANKS = ["上位", "中堅", "下位"]
STYLES = ["逃げ", "差し", "まくり差し", "まくり"]

DEFAULTS = [
    (1, "海老澤泰行", 31, "逃げ", 6.79, 0.0, 54.4, 6.77, "1-1-1-1-3-1-4-1", "3952/A1", "F0/L0", 0.14, ".22", 6),
    (2, "櫻井優", 73, "差し", 6.90, 0.0, 53.1, 4.79, "3-1-3-1-2-6-1", "4731/B1", "F0/L0", 0.16, ".15", 1),
    (3, "後藤翔之", 36, "まくり差し", 6.87, 0.0, 54.5, 6.16, "2-3-1-4-3-4-1", "5368/B1", "F1/L0", 0.17, ".15", 1),
    (4, "向後龍一", 64, "まくり", 6.76, -0.5, 52.0, 6.06, "1-3-4-1-2-5-3-2", "3641/A1", "F0/L0", 0.17, ".22", 3),
    (5, "田代達也", 50, "まくり", 6.88, 0.5, 52.4, 5.87, "4-4-1-1-1-3-2", "5226/B1", "F0/L0", 0.16, ".15", 2),
    (6, "塚越海斗", 51, "差し", 6.86, 0.0, 53.3, 6.37, "3-2-3-2-2-2-2-2", "4857/A1", "F1/L0", 0.16, ".14", 3),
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
    .st-board { background: linear-gradient(180deg, #7DD3FC 0%, #BAE6FD 100%); border: 2px solid #1D4ED8; border-radius: 10px; overflow: hidden; margin-bottom: 12px; }
    .st-head { background: #1D4ED8; color: #fff; font-weight: 800; text-align: center; padding: 6px; font-size: 13px; }
    .st-row { display: grid; grid-template-columns: 44px 1fr 78px; align-items: center; border-top: 1px solid rgba(29,78,216,0.25); padding: 5px 8px; position: relative; }
    .st-waku { width: 32px; height: 32px; display: flex; align-items: center; justify-content: center; font-weight: 900; border: 1.5px solid #334155; }
    .st-lane { position: relative; height: 34px; display: flex; align-items: center; }
    .st-line { position: absolute; right: 16%; top: 0; bottom: 0; width: 3px; background: #F59E0B; }
    .st-boat { position: relative; z-index: 2; padding: 3px 10px; border-radius: 6px; font-size: 12px; font-weight: 900; border: 1.5px solid #0F172A; box-shadow: 0 2px 4px rgba(0,0,0,0.18); }
    .st-val { text-align: right; font-weight: 900; font-size: 13px; }
    .st-f { color: #DC2626; }
    </style>
    """,
    unsafe_allow_html=True,
)


def norm_player_key(name: str) -> str:
    return str(name).replace(" ", "").replace("\u3000", "").strip()


def parse_ex_table_paste(text: str) -> list[dict]:
    """1\t\t海老澤 泰行\t54.4kg\t6.79\t0.0... 形式から展示タイム・体重・チルトを抽出"""
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    parsed = []
    for ln in lines:
        m
