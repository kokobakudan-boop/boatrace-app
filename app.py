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

    /* 公式スタート展示に近い水色ボード＆黄線基準の配置 */
    .st-board {
        background: repeating-linear-gradient(
            180deg,
            #8CD3F5 0px,
            #A6E1FA 18px,
            #7BC8EE 36px
        );
        border: 2px solid #1D4ED8;
        border-radius: 10px;
        overflow: hidden;
        margin-bottom: 12px;
    }
    .st-head {
        background: #1D4ED8;
        color: #fff;
        font-weight: 800;
        text-align: center;
        padding: 6px;
        font-size: 13px;
    }
    .st-row {
        display: grid;
        grid-template-columns: 44px 1fr 74px;
        align-items: center;
        border-top: 1px solid rgba(29, 78, 216, 0.22);
        padding: 6px 8px;
    }
    .st-waku {
        width: 32px;
        height: 32px;
        display: flex;
        align-items: center;
        justify-content: center;
        font-weight: 900;
        border: 1.5px solid #334155;
    }
    .st-lane {
        position: relative;
        height: 34px;
        display: flex;
        align-items: center;
        overflow: hidden;
    }
    /* 黄色のスタートライン（レーン右端から16%の位置に固定） */
    .st-line {
        position: absolute;
        left: 84%;
        top: 0;
        bottom: 0;
        width: 3px;
        background: #FACC15;
        box-shadow: 0 0 0 1px rgba(180, 83, 9, 0.35);
        z-index: 1;
    }
    .st-boat {
        position: relative;
        z-index: 2;
        padding: 3px 9px;
        border-radius: 6px;
        font-size: 12px;
        font-weight: 900;
        border: 1.5px solid #0F172A;
        box-shadow: 0 2px 4px rgba(0, 0, 0, 0.2);
        white-space: nowrap;
    }
    .st-val { text-align: right; font-weight: 900; font-size: 13px; padding-left: 6px; }
    .st-f { color: #DC2626; }
    </style>
    """,
    unsafe_allow_html=True,
)


def norm_player_key(name: str) -> str:
    return str(name).replace(" ", "").replace("\u3000", "").strip()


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
            results.append({
                "waku": waku,
                "course": course_idx,
                "ex_st": m.group(2).upper(),
            })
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
                results.append({
                    "waku": waku,
                    "course": course_idx,
                    "ex_st": tokens[i + 1].upper(),
                })
                course_idx += 1
            i += 2
            continue
        i += 1

    return results


def calc_boat_left_pct(course: int, ex_st_text: str) -> int:
    """
    黄線（left: 84%）を基準に、コース順の階段＋展示STのズレを反映したボートの left% を返す。
    """
    is_f, val = parse_ex_st_value(ex_st_text)
    # 1コースは少し手前、6コースは黄線直前になる階段ベース
    base_at_line = 50 + (course - 1) * 5.2  # 1C:50%, 6C:76%

    if val is None:
        return max(12, min(86, int(base_at_line)))

    if is_f:
        # フライングは黄線（84%）を越える（F.09 なら 86% 付近）
        offset = min(14.0, val * 120.0)
        pos = 76.0 + offset
    else:
        # 遅いST（例: .15〜.22）ほど左へ下げる、速いST（例: .01〜.09）ほど黄線へ寄せる
        st_shift = (0.14 - val) * 160.0
        pos = base_at_line + st_shift

    return max(10, min(89, int(round(pos))))


# ヘッダー
st.markdown(
    """
    <div class="kb-hero">
        <div class="kb-hero-title">艇メモ（競艇日和×テレボート風 予想ノート）</div>
        <div class="kb-hero-desc">場特性・風向風速・スタート展示ST・選手/モーター備考メモ</div>
    </div>
    """,
    unsafe_allow_html=True,
)

# コントロールバー
with st.container(border=True):
    c_v, c_r, c_wd, c_ws, c_b, c_f = st.columns([1.9, 0.9, 1.1, 1.0, 1.1, 1.1])
    venue_idx = c_v.selectbox(
        "開催場（24場）",
        options=list(range(len(VENUES_24))),
        format_func=lambda i: f"{i + 1:02d} {VENUES_24[i]}",
        index=23,
    )
    venue = VENUES_24[venue_idx]
    race_no = c_r.selectbox("R", [f"{i}R" for i in range(1, 13)])
    wind_dir = c_wd.selectbox("風向", WIND_DIRS)
    wind_speed = c_ws.number_input("風速(m)", 0.0, 15.0, 0.0, step=1.0)
    bio_enabled = c_b.toggle("バイオ補正", value=True)
    f_penalty_enabled = c_f.toggle("F持ち減点", value=False)

base_master = load_motors_csv("data/motors.csv")
session_master = st.session_state.setdefault("session_motors", {})
merged_master = {**base_master, **session_master}

player_memos: dict[str, str] = st.session_state.setdefault("player_memos", {})
motor_memos: dict[str, str] = st.session_state.setdefault("motor_memos", {})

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

tab_pred, tab_entry, tab_choku, tab_memo = st.tabs([
    "🏆 予想・買い目",
    "📋 出走・取込",
    "⏱ 直前情報（展示）",
    "📝 備考メモ管理",
])

# --- タブ2: 出走・取込 ---
with tab_entry:
    t_hp, t_pdf, t_mot = st.tabs(["公式HPコピペ", "出走表PDF", "モーター評価"])
    with t_hp:
        entry_text = st.text_area("1〜6号艇を貼り付け", height=150, key=f"et_{venue}_{race_no}")
        if st.button("出走表を反映", type="primary", key=f"btn_et_{venue}_{race_no}"):
            parsed = parse_entry_lines(entry_text)
            if not parsed:
                st.warning("抽出できませんでした。直前情報なら「直前情報（展示）」タブへ貼ってください。")
            else:
                for item in parsed:
                    w = item["waku"]
                    st.session_state[f"player_{venue}_{race_no}_{w}"] = item["player"]
                    st.session_state[f"motor_{venue}_{race_no}_{w}"] = item["motor_no"]
                    if item.get("nat_rate") is not None:
                        st.session_state[f"nat_{venue}_{race_no}_{w}"] = item["nat_rate"]
                    if item.get("series_results"):
                        st.session_state[f"series_{venue}_{race_no}_{w}"] = item["series_results"]
                    if item.get("reg_class"):
                        st.session_state[f"reg_{venue}_{race_no}_{w}"] = item["reg_class"]
                    if item.get("fl_text"):
                        st.session_state[f"fl_{venue}_{race_no}_{w}"] = item["fl_text"]
                    if item.get("avg_st") is not None:
                        st.session_state[f"st_{venue}_{race_no}_{w}"] = item["avg_st"]
                st.rerun()
    with t_pdf:
        up_pdf = st.file_uploader("出走表PDF", type=["pdf"], key=f"up_pdf_{venue}_{race_no}")
        if up_pdf is not None:
            st.text_area("抽出テキスト", value=extract_text_from_pdf(up_pdf.getvalue()), height=120)
    with t_mot:
        mot_text = st.text_area("例: 8 48.5 伸び◎", height=110, key=f"mt_{venue}_{race_no}")
        if st.button("モーター評価を反映", key=f"btn_mt_{venue}_{race_no}"):
            session_master.update(parse_motor_lines(venue, mot_text))
            st.rerun()

    st.divider()
    for waku in range(1, 7):
        p_name = st.session_state[f"player_{venue}_{race_no}_{waku}"]
        m_no = st.session_state[f"motor_{venue}_{race_no}_{waku}"]
        p_key = norm_player_key(p_name)
        m_key = f"{venue}_{m_no}"
        with st.expander(f"{waku}号艇：{p_name}（機{m_no}）", expanded=(waku <= 2)):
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

# --- タブ3: 直前情報（展示） ---
with tab_choku:
    col_cz1, col_cz2 = st.columns(2, gap="large")

    with col_cz1:
        st.markdown("#### ① 展示タイム・体重・チルト")
        cz_text = st.text_area(
            "直前情報コピペ欄（例: 中澤和志 52.0kg 6.77 -0.5）",
            height=160,
            key=f"cz_{venue}_{race_no}",
        )
        if st.button("① 展示タイム・体重・チルトを反映", type="primary", key=f"btn_cz_{venue}_{race_no}"):
            parsed_ex = parse_ex_table_paste(cz_text)
            if parsed_ex:
                for item in parsed_ex:
                    w = item["waku"]
                    st.session_state[f"weight_{venue}_{race_no}_{w}"] = item["weight"]
                    st.session_state[f"ex_{venue}_{race_no}_{w}"] = item["ex_time"]
                    st.session_state[f"tilt_{venue}_{race_no}_{w}"] = item["tilt"]
                st.success(f"{len(parsed_ex)}艇分の展示タイム等を反映しました。")
                st.rerun()
            else:
                parsed_cz = parse_chokuzen_text(cz_text)
                if parsed_cz:
                    for item in parsed_cz:
                        w = item.get("waku")
                        if w:
                            st.session_state[f"weight_{venue}_{race_no}_{w}"] = item["weight"]
                            st.session_state[f"ex_{venue}_{race_no}_{w}"] = item["ex_time"]
                            st.session_state[f"tilt_{venue}_{race_no}_{w}"] = item["tilt"]
                    st.success(f"{len(parsed_cz)}艇分の展示タイム等を反映しました。")
                    st.rerun()
                else:
                    st.warning("読み取れませんでした。「体重(kg)・展示タイム・チルト」を含む行を貼ってください。")

    with col_cz2:
        st.markdown("#### ② スタート展示（並び・ST）")
        st_ex_text = st.text_area(
            "スタート展示コピペ欄（例: 1 F.01 / 2 .09 / 3 .01）",
            height=160,
            key=f"stex_area_{venue}_{race_no}",
        )
        if st.button("② スタート展示（並び・ST）を反映", type="primary", key=f"btn_stex_{venue}_{race_no}"):
            parsed_st = parse_start_ex_paste(st_ex_text)
            if parsed_st:
                for item in parsed_st:
                    w = item["waku"]
                    st.session_state[f"course_{venue}_{race_no}_{w}"] = item["course"]
                    st.session_state[f"ex_st_{venue}_{race_no}_{w}"] = item["ex_st"]
                st.success(f"{len(parsed_st)}艇分の進入・展示STを反映しました。")
                st.rerun()
            else:
                st.warning("読み取れませんでした。「1 F.01」や「2 .09」のような形式で貼ってください。")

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
boats = []
for waku in range(1, 7):
    p_name = st.session_state[f"player_{venue}_{race_no}_{waku}"]
    m_no = st.session_state[f"motor_{venue}_{race_no}_{waku}"]
    p_key = norm_player_key(p_name)
    m_key = f"{venue}_{m_no}"
    boats.append({
        "waku": waku,
        "player": p_name,
        "motor_no": m_no,
        "motor_rank": st.session_state[f"rank_{venue}_{race_no}_{waku}"],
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

ranked = calc_scores(boats, venue=venue, wind_dir=wind_dir, wind_speed=wind_speed, bio_enabled=bio_enabled, f_penalty_enabled=f_penalty_enabled)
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

    left_col, right_col = st.columns([1.1, 1.0], gap="large")

    with left_col:
        st.markdown(f"#### 📊 {venue} {race_no} 予想ランキング")
        for idx, b in enumerate(ranked, start=1):
            mark = "◎" if idx == 1 else ("○" if idx == 2 else ("▲" if idx == 3 else "△"))
            bg = WAKU_COLORS[b["waku"]]
            fg = "#0F172A" if b["waku"] in (1, 5) else "#FFFFFF"
            f_html = f"<span class='kb-f-alert'>⚠F{b['f_count']}</span>" if b["f_count"] > 0 else ""
            st_html = f"<span class='kb-f-alert'>{b['st_tag']}</span>" if b["st_tag"] else ""
            pm_html = f"<span class='kb-memo-player'>👤{b['player_memo']}</span>" if b["player_memo"] else ""
            mm_html = f"<span class='kb-memo-motor'>⚙{b['motor_memo']}</span>" if b["motor_memo"] else ""
            st.markdown(
                f"<div class='kb-compact-card'><div style='display:flex;align-items:flex-start;'>"
                f"<span class='kb-waku' style='background:{bg};color:{fg};'>{b['waku']}</span>"
                f"<div><div style='font-size:14px;font-weight:800;'>{mark} {b['player']}{f_html}{st_html}</div>"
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

        # スタート展示ボート図（黄線基準で配置）
        st_rows = []
        for b in sorted(boats, key=lambda x: x["course"]):
            w = b["waku"]
            bg = WAKU_COLORS[w]
            fg = "#0F172A" if w in (1, 5) else "#FFFFFF"
            is_f, val = parse_ex_st_value(b["ex_st"])
            st_cls = "st-f" if is_f else ""
            boat_left = calc_boat_left_pct(b["course"], b["ex_st"])
            st_rows.append(
                f"<div class='st-row'>"
                f"<div class='st-waku' style='background:{bg};color:{fg};'>{w}</div>"
                f"<div class='st-lane'><div class='st-line'></div>"
                f"<div class='st-boat' style='background:{bg};color:{fg};position:absolute;left:{boat_left}%;transform:translateX(-100%);'>🚤 {w}</div></div>"
                f"<div class='st-val {st_cls}'>{b['ex_st']}</div></div>"
            )
        st.markdown(
            f"<div class='st-board'><div class='st-head'>スタート展示（並び・ST）</div>{''.join(st_rows)}</div>",
            unsafe_allow_html=True,
        )

# --- タブ4: 備考メモ管理 ---
with tab_memo:
    c_l, c_r = st.columns(2)
    with c_l:
        st.markdown("##### 👤 選手メモ")
        st.dataframe(pd.DataFrame([{"選手": k, "メモ": v} for k, v in sorted(player_memos.items())]), hide_index=True, use_container_width=True)
    with c_r:
        st.markdown("##### ⚙️ モーターメモ")
        st.dataframe(pd.DataFrame([{"キー": k, "メモ": v} for k, v in sorted(motor_memos.items())]), hide_index=True, use_container_width=True)
