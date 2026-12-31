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
        display: inline-flex;
        align-items: center;
        justify-content: center;
        width: 30px;
        height: 30px;
        border-radius: 8px;
        font-weight: 900;
        font-size: 14px;
        border: 1.5px solid #94A3B8;
        margin-right: 10px;
        flex-shrink: 0;
    }
    .kb-chip {
        display: inline-block;
        background: #F1F5F9;
        color: #334155;
        border-radius: 6px;
        padding: 2px 7px;
        font-size: 11px;
        font-weight: 600;
        margin-right: 5px;
        margin-top: 4px;
    }
    .kb-score-val {
        font-size: 20px;
        font-weight: 900;
        color: #0C4A6E;
        line-height: 1.1;
        text-align: right;
    }
    .kb-bar-bg {
        width: 96px;
        height: 7px;
        background: #E2E8F0;
        border-radius: 999px;
        overflow: hidden;
        margin-top: 5px;
    }
    .kb-bar-fill {
        height: 100%;
        background: linear-gradient(90deg, #0284C7, #06B6D4, #10B981);
        border-radius: 999px;
    }
    .kb-compact-card {
        background: #FFFFFF;
        border: 1px solid #CBD5E1;
        border-radius: 10px;
        padding: 9px 12px;
        margin-bottom: 7px;
        display: flex;
        justify-content: space-between;
        align-items: center;
        gap: 8px;
        box-shadow: 0 2px 8px rgba(15, 23, 42, 0.04);
    }
    .tb-sheet {
        background: #FFFFFF;
        border: 2px solid #0C4A6E;
        border-radius: 14px;
        overflow: hidden;
        box-shadow: 0 6px 18px rgba(12, 74, 110, 0.08);
        margin-bottom: 14px;
    }
    .tb-sheet-head {
        background: linear-gradient(90deg, #0C4A6E 0%, #0284C7 100%);
        color: #FFFFFF;
        padding: 9px 14px;
        font-size: 13px;
        font-weight: 800;
        display: flex;
        justify-content: space-between;
        align-items: center;
    }
    .tb-grid {
        display: grid;
        grid-template-columns: 56px repeat(6, 1fr);
        border-top: 1px solid #CBD5E1;
        align-items: center;
        text-align: center;
    }
    .tb-row-label {
        background: #F1F5F9;
        color: #0F172A;
        font-size: 12px;
        font-weight: 800;
        padding: 10px 4px;
        border-right: 1px solid #CBD5E1;
    }
    .tb-cell {
        padding: 7px 4px;
        border-right: 1px solid #E2E8F0;
    }
    .tb-cell:last-child { border-right: none; }
    .tb-ball {
        display: inline-flex;
        align-items: center;
        justify-content: center;
        width: 34px;
        height: 34px;
        border-radius: 50%;
        font-size: 15px;
        font-weight: 900;
        border: 2px solid #CBD5E1;
        color: #94A3B8;
        background: #F8FAFC;
    }
    .tb-ball-on {
        border-color: #0F172A;
        box-shadow: 0 2px 6px rgba(15, 23, 42, 0.28);
        transform: scale(1.06);
    }
    .tb-points-bar {
        background: #F0F9FF;
        border-top: 1px solid #BAE6FD;
        padding: 9px 14px;
        display: flex;
        justify-content: space-between;
        align-items: center;
        font-size: 13px;
        font-weight: 800;
        color: #0C4A6E;
    }
    </style>
    """,
    unsafe_allow_html=True,
)


def norm_player_key(name: str) -> str:
    return str(name).replace(" ", "").replace("\u3000", "").strip()


def apply_parsed_entries(parsed, target_venue, target_race, master, session_motors):
    for item in parsed:
        w = item["waku"]
        m_no = item["motor_no"]
        st.session_state[f"player_{target_venue}_{target_race}_{w}"] = item["player"]
        st.session_state[f"motor_{target_venue}_{target_race}_{w}"] = m_no

        if item.get("motor_rate2") is not None:
            session_motors[(target_venue, m_no)] = {
                "rate2": item["motor_rate2"],
                "rate3": None,
                "memo": "出走表取込",
                "updated_at": "session",
            }
            master[(target_venue, m_no)] = session_motors[(target_venue, m_no)]

        st.session_state[f"rank_{target_venue}_{target_race}_{w}"] = infer_motor_rank(
            master.get((target_venue, m_no))
        )
        if item.get("nat_rate") is not None:
            st.session_state[f"nat_{target_venue}_{target_race}_{w}"] = item["nat_rate"]
        if item.get("series_results"):
            st.session_state[f"series_{target_venue}_{target_race}_{w}"] = item["series_results"]
        if item.get("reg_class"):
            st.session_state[f"reg_{target_venue}_{target_race}_{w}"] = item["reg_class"]
        if item.get("fl_text"):
            st.session_state[f"fl_{target_venue}_{target_race}_{w}"] = item["fl_text"]
        if item.get("avg_st") is not None:
            st.session_state[f"st_{target_venue}_{target_race}_{w}"] = item["avg_st"]


# ヘッダー
st.markdown(
    """
    <div class="kb-hero">
        <div class="kb-hero-tag">BOATRACE DAILY NOTE · ALL 24 VENUES</div>
        <div class="kb-hero-title">艇メモ（競艇日和×テレボート風 予想ノート）</div>
        <div class="kb-hero-desc">全24場対応・F持ち表示・直前情報コピペ・選手/モーター備考メモ</div>
    </div>
    """,
    unsafe_allow_html=True,
)

# コントロールバー
with st.container(border=True):
    c_v, c_r, c_th, c_b, c_f = st.columns([2.0, 1.0, 1.4, 1.3, 1.3])
    venue_idx = c_v.selectbox(
        "開催場（24場）",
        options=list(range(len(VENUES_24))),
        format_func=lambda i: f"{i + 1:02d} {VENUES_24[i]}",
        index=11,
    )
    venue = VENUES_24[venue_idx]
    race_no = c_r.selectbox("R", [f"{i}R" for i in range(1, 13)])
    diff_threshold = c_th.slider("本命判定差(pt)", 0.0, 30.0, 10.0, 1.0)
    bio_enabled = c_b.toggle("バイオ補正", value=True)
    f_penalty_enabled = c_f.toggle("F持ち減点", value=False)

base_master = load_motors_csv("data/motors.csv")
session_master = st.session_state.setdefault("session_motors", {})
merged_master = {**base_master, **session_master}

player_memos: dict[str, str] = st.session_state.setdefault("player_memos", {})
motor_memos: dict[str, str] = st.session_state.setdefault("motor_memos", {})

# 初期値セット
for waku, dp, dm, ds, dex, dtil, dw, dn, dsr, dreg, dfl, dst in DEFAULTS:
    st.session_state.setdefault(f"player_{venue}_{race_no}_{waku}", dp)
    st.session_state.setdefault(f"motor_{venue}_{race_no}_{waku}", dm)
    st.session_state.setdefault(
        f"rank_{venue}_{race_no}_{waku}",
        infer_motor_rank(merged_master.get((venue, dm))),
    )
    st.session_state.setdefault(f"style_{venue}_{race_no}_{waku}", ds)
    st.session_state.setdefault(f"ex_{venue}_{race_no}_{waku}", dex)
    st.session_state.setdefault(f"tilt_{venue}_{race_no}_{waku}", dtil)
    st.session_state.setdefault(f"weight_{venue}_{race_no}_{waku}", dw)
    st.session_state.setdefault(f"nat_{venue}_{race_no}_{waku}", dn)
    st.session_state.setdefault(f"series_{venue}_{race_no}_{waku}", dsr)
    st.session_state.setdefault(f"reg_{venue}_{race_no}_{waku}", dreg)
    st.session_state.setdefault(f"fl_{venue}_{race_no}_{waku}", dfl)
    st.session_state.setdefault(f"st_{venue}_{race_no}_{waku}", dst)

tab_pred, tab_entry, tab_choku, tab_memo = st.tabs([
    "🏆 予想・買い目",
    "📋 出走・取込",
    "⏱ 直前情報（展示）",
    "📝 備考メモ管理",
])

# --- タブ2: 出走・取込 ---
with tab_entry:
    st.markdown("#### 公式HPコピペ・PDF・モーター評価の取込")
    t_hp, t_pdf, t_mot = st.tabs(["公式HPコピペ", "出走表PDF", "モーター評価"])

    with t_hp:
        entry_text = st.text_area("1〜6号艇をそのまま貼り付け", height=160, key=f"et_{venue}_{race_no}")
        if st.button("出走表を反映", type="primary", key=f"btn_et_{venue}_{race_no}"):
            parsed = parse_entry_lines(entry_text)
            if not parsed:
                st.warning("抽出できませんでした。1〜6枠が含まれるテキストを貼り付けてください。")
            else:
                apply_parsed_entries(parsed, venue, race_no, merged_master, session_master)
                st.success(f"{len(parsed)}艇分を反映しました。")
                st.rerun()

    with t_pdf:
        up_pdf = st.file_uploader("出走表PDF", type=["pdf"], key=f"up_pdf_{venue}_{race_no}")
        if up_pdf is not None:
            st.session_state[f"pdf_txt_{venue}_{race_no}"] = extract_text_from_pdf(up_pdf.getvalue())
        pdf_edit = st.text_area(
            "抽出テキスト",
            value=st.session_state.get(f"pdf_txt_{venue}_{race_no}", ""),
            height=130,
            key=f"pe_{venue}_{race_no}",
        )
        if st.button("PDF内容を反映", key=f"btn_pdf_{venue}_{race_no}"):
            parsed = parse_entry_lines(pdf_edit)
            if parsed:
                apply_parsed_entries(parsed, venue, race_no, merged_master, session_master)
                st.success(f"{len(parsed)}艇分を反映しました。")
                st.rerun()
            else:
                st.warning("自動抽出できませんでした。")

    with t_mot:
        mot_text = st.text_area("例: 8 48.5 伸び◎", height=120, key=f"mt_{venue}_{race_no}")
        if st.button("モーター評価を反映", key=f"btn_mt_{venue}_{race_no}"):
            pm = parse_motor_lines(venue, mot_text)
            session_master.update(pm)
            st.success(f"{len(pm)}件のモーター評価を反映しました。")
            st.rerun()

    st.divider()
    st.markdown("#### 各艇の個別編集（選手メモ・モーターメモもここで直接記入）")
    for waku in range(1, 7):
        p_name = st.session_state[f"player_{venue}_{race_no}_{waku}"]
        m_no = st.session_state[f"motor_{venue}_{race_no}_{waku}"]
        p_key = norm_player_key(p_name)
        m_key = f"{venue}_{m_no}"
        fl_now = st.session_state[f"fl_{venue}_{race_no}_{waku}"]
        f_cnt = parse_flying_count(fl_now)
        f_mark = f" ⚠️F{f_cnt}" if f_cnt > 0 else ""

        with st.expander(
            f"{waku}号艇：{p_name}（{st.session_state[f'reg_{venue}_{race_no}_{waku}']} / 機{m_no}）{f_mark}",
            expanded=(waku <= 2),
        ):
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
            new_pm = mc1.text_input(
                f"選手メモ（{p_name}）",
                value=player_memos.get(p_key, ""),
                placeholder="例：ST早い、3コースまくり差し得意",
                key=f"pm_in_{venue}_{race_no}_{waku}_{p_key}",
            )
            new_mm = mc2.text_input(
                f"モーターメモ（{venue} 機{m_no}）",
                value=motor_memos.get(m_key, ""),
                placeholder="例：伸び◎、出足弱め",
                key=f"mm_in_{venue}_{race_no}_{waku}_{m_key}",
            )
            if p_key:
                if new_pm.strip():
                    player_memos[p_key] = new_pm.strip()
                elif p_key in player_memos and new_pm == "":
                    del player_memos[p_key]
            if new_mm.strip():
                motor_memos[m_key] = new_mm.strip()
            elif m_key in motor_memos and new_mm == "":
                del motor_memos[m_key]

# --- タブ3: 直前情報（展示） ---
with tab_choku:
    st.markdown("#### 展示後の直前情報をコピペして一括反映")
    st.caption("体重・展示タイム・チルト（例: `中澤 和志 52.0kg 6.77 -0.5`）を貼ると予想が即再計算されます。")
    cz_text = st.text_area("直前情報コピペ欄", height=180, key=f"cz_{venue}_{race_no}")
    if st.button("直前情報を予想に反映", type="primary", key=f"btn_cz_{venue}_{race_no}"):
        parsed_cz = parse_chokuzen_text(cz_text)
        if not parsed_cz:
            st.warning("直前情報を読み取れませんでした。「体重(kg)・展示タイム・チルト」が含まれる行を貼ってください。")
        else:
            updated = 0
            for item in parsed_cz:
                target_w = item.get("waku")
                if target_w is None:
                    for w in range(1, 7):
                        cur = norm_player_key(st.session_state[f"player_{venue}_{race_no}_{w}"])
                        if cur and item["player"] and cur == item["player"]:
                            target_w = w
                            break
                if target_w is not None:
                    st.session_state[f"weight_{venue}_{race_no}_{target_w}"] = item["weight"]
                    st.session_state[f"ex_{venue}_{race_no}_{target_w}"] = item["ex_time"]
                    st.session_state[f"tilt_{venue}_{race_no}_{target_w}"] = item["tilt"]
                    updated += 1
            st.success(f"{updated}艇分の直前情報（展示・チルト・体重）を反映しました。")
            st.rerun()

    st.divider()
    for waku in range(1, 7):
        cc1, cc2, cc3, cc4 = st.columns([2, 1.3, 1.3, 1.3])
        cc1.markdown(f"**{waku}号艇 {st.session_state[f'player_{venue}_{race_no}_{waku}']}**")
        cc2.number_input("体重(kg)", 45.0, 65.0, step=0.1, format="%.1f", key=f"weight_{venue}_{race_no}_{waku}")
        cc3.number_input("展示タイム", 6.40, 7.20, step=0.01, format="%.2f", key=f"ex_{venue}_{race_no}_{waku}")
        cc4.number_input("チルト", -0.5, 3.0, step=0.5, format="%.1f", key=f"tilt_{venue}_{race_no}_{waku}")

# 全艇データ収集
boats = []
for waku in range(1, 7):
    p_name = st.session_state[f"player_{venue}_{race_no}_{waku}"]
    m_no = st.session_state[f"motor_{venue}_{race_no}_{waku}"]
    info = merged_master.get((venue, m_no))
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
        "motor_rate2": info.get("rate2") if info else None,
        "player_memo": player_memos.get(p_key, ""),
        "motor_memo": motor_memos.get(m_key, ""),
    })

ranked = calc_scores(boats, bio_enabled=bio_enabled, f_penalty_enabled=f_penalty_enabled)
race_label, race_reason = judge_race_type(ranked, diff_threshold=diff_threshold)
scenario = suggest_scenario(ranked)
formations = suggest_formations(ranked)

# --- タブ1: 予想・買い目（競艇日和 × テレボート風） ---
with tab_pred:
    b_cls = "kb-b-honmei" if race_label == "本命レース" else "kb-b-ana"
    box_cls = "kb-honmei" if race_label == "本命レース" else "kb-ana"
    st.markdown(
        f"<div class='{box_cls}'>"
        f"<span class='kb-badge {b_cls}'>{race_label}</span>"
        f"<span style='font-weight:800;color:#0F172A;'>{race_reason}</span>"
        f"<div style='margin-top:5px;font-size:13px;color:#334155;'>💡 {scenario}</div>"
        f"</div>",
        unsafe_allow_html=True,
    )

    left_col, right_col = st.columns([1.15, 1.0], gap="large")

    with left_col:
        st.markdown(f"#### 📊 {venue} {race_no} 予想ランキング（競艇日和風）")
        best_ex = min(b["ex_time"] for b in boats)
        max_score = max((b["score"] for b in ranked), default=1.0) or 1.0

        for idx, b in enumerate(ranked, start=1):
            mark = "◎" if idx == 1 else ("○" if idx == 2 else ("▲" if idx == 3 else "△"))
            bg = WAKU_COLORS[b["waku"]]
            fg = "#0F172A" if b["waku"] in (1, 5) else "#FFFFFF"
            pct = max(8, min(100, int((b["score"] / max_score) * 100)))
            f_html = f"<span class='kb-f-alert'>⚠F{b['f_count']}</span>" if b["f_count"] > 0 else ""
            ex_top_html = "<span class='kb-top-ex'>展示1位</span>" if b["ex_time"] == best_ex else ""
            pm_html = f"<span class='kb-memo-player'>👤{b['player_memo']}</span>" if b["player_memo"] else ""
            mm_html = f"<span class='kb-memo-motor'>⚙{b['motor_memo']}</span>" if b["motor_memo"] else ""

            st.markdown(
                f"<div class='kb-compact-card'>"
                f"<div style='display:flex;align-items:flex-start;min-width:0;'>"
                f"<span class='kb-waku' style='background:{bg};color:{fg};'>{b['waku']}</span>"
                f"<div style='min-width:0;'>"
                f"<div style='font-size:14px;font-weight:800;color:#0F172A;'>{mark} {b['player']}"
                f"<span style='font-size:11px;color:#64748B;font-weight:600;'> {b['reg_class']}</span>"
                f"{f_html}{ex_top_html}</div>"
                f"<div>"
                f"<span class='kb-chip'>ST {b['avg_st']:.2f}</span>"
                f"<span class='kb-chip'>展示 {b['ex_time']:.2f}</span>"
                f"<span class='kb-chip'>ﾁﾙﾄ {b['tilt']:+.1f}</span>"
                f"<span class='kb-chip'>機{b['motor_no']} {b['motor_rank']}</span>"
                f"<span class='kb-chip'>全国 {b['nat_rate']:.2f}</span>"
                f"</div>"
                f"<div>{pm_html}{mm_html}</div>"
                f"</div>"
                f"</div>"
                f"<div style='flex-shrink:0;'>"
                f"<div class='kb-score-val'>{b['score']:.1f}<span style='font-size:10px;color:#64748B;'> pt</span></div>"
                f"<div class='kb-bar-bg'><div class='kb-bar-fill' style='width:{pct}%;'></div></div>"
                f"</div>"
                f"</div>",
                unsafe_allow_html=True,
            )

    with right_col:
        st.markdown("#### 🎯 フォーメーション（テレボート風）")
        parts = [p.strip() for p in formations["formation_3t"].split("-")]
        first_set = {int(c) for c in parts[0] if c.isdigit()} if len(parts) > 0 else set()
        second_set = {int(c) for c in parts[1] if c.isdigit()} if len(parts) > 1 else set()
        third_set = {int(c) for c in parts[2] if c.isdigit()} if len(parts) > 2 else set()

        combos = [
            f"{a}-{b}-{c}"
            for a in sorted(first_set)
            for b in sorted(second_set)
            for c in sorted(third_set)
            if len({a, b, c}) == 3
        ]

        def make_row_html(label: str, selected: set[int]) -> str:
            cells = []
            for w in range(1, 7):
                if w in selected:
                    bg = WAKU_COLORS[w]
                    fg = "#0F172A" if w in (1, 5) else "#FFFFFF"
                    cells.append(
                        f"<div class='tb-cell'><span class='tb-ball tb-ball-on' style='background:{bg};color:{fg};'>{w}</span></div>"
                    )
                else:
                    cells.append(f"<div class='tb-cell'><span class='tb-ball'>{w}</span></div>")
            return f"<div class='tb-grid'><div class='tb-row-label'>{label}</div>{''.join(cells)}</div>"

        st.markdown(
            f"<div class='tb-sheet'>"
            f"<div class='tb-sheet-head'><span>3連単 フォーメーション</span><span>{formations['pattern']}</span></div>"
            f"{make_row_html('1着', first_set)}"
            f"{make_row_html('2着', second_set)}"
            f"{make_row_html('3着', third_set)}"
            f"<div class='tb-points-bar'><span>{formations['formation_3t']}</span><span>合計 {len(combos)} 点（¥{len(combos) * 100:,}）</span></div>"
            f"</div>",
            unsafe_allow_html=True,
        )

        st.markdown(
            f"<div class='kb-card' style='padding:12px 14px;'>"
            f"<div style='font-size:12px;color:#475569;margin-bottom:6px;'>{formations['note']}</div>"
            f"<div style='font-size:12px;font-weight:700;color:#0F172A;'>買い目一覧：</div>"
            f"<div style='font-family:monospace;font-size:13px;color:#0C4A6E;margin-top:3px;'>{' '.join(combos)}</div>"
            f"</div>",
            unsafe_allow_html=True,
        )

        st.markdown("#### 📋 出走一覧（備考メモ付き）")
        rows = []
        for b in sorted(boats, key=lambda x: x["waku"]):
            f_cnt = parse_flying_count(b["fl_text"])
            fl_disp = f"⚠{b['fl_text']}" if f_cnt > 0 else b["fl_text"]
            avg_fin = parse_series_avg(b["series_results"])
            rows.append({
                "枠": b["waku"],
                "選手": b["player"],
                "F/L": fl_disp,
                "機": b["motor_no"],
                "平均": f"{avg_fin:.2f}" if avg_fin is not None else "-",
                "選手メモ": b["player_memo"],
                "機メモ": b["motor_memo"],
            })
        st.dataframe(pd.DataFrame(rows), hide_index=True, use_container_width=True)

# --- タブ4: 備考メモ管理 ---
with tab_memo:
    st.markdown("#### 登録済みの選手メモ・モーターメモ（全レース共通で自動表示）")
    mc_left, mc_right = st.columns(2)

    with mc_left:
        st.markdown("##### 👤 選手メモ")
        if player_memos:
            p_df = pd.DataFrame([{"選手": k, "メモ": v} for k, v in sorted(player_memos.items())])
            st.dataframe(p_df, hide_index=True, use_container_width=True)
        else:
            st.caption("まだ選手メモはありません。「出走・取込」タブの各艇欄から入力できます。")

    with mc_right:
        st.markdown("##### ⚙️ モーターメモ（場×機No）")
        if motor_memos:
            m_df = pd.DataFrame(
                [
                    {"場": k.split("_", 1)[0], "機No": k.split("_", 1)[1], "メモ": v}
                    for k, v in sorted(motor_memos.items())
                ]
            )
            st.dataframe(m_df, hide_index=True, use_container_width=True)
        else:
            st.caption("まだモーターメモはありません。「出走・取込」タブの各艇欄から入力できます。")

    st.divider()
    st.markdown("##### 💾 メモのバックアップ（CSV保存・復元）")
    all_rows = [{"種別": "選手", "キー": k, "メモ": v} for k, v in player_memos.items()]
    all_rows += [{"種別": "モーター", "キー": k, "メモ": v} for k, v in motor_memos.items()]
    if all_rows:
        export_df = pd.DataFrame(all_rows)
        st.download_button(
            "備考メモ(CSV)を保存",
            data=export_df.to_csv(index=False).encode("utf-8-sig"),
            file_name="boatrace_memos.csv",
            mime="text/csv",
        )

    up_memo = st.file_uploader("保存した備考メモ(CSV)を読み込む", type=["csv"], key="up_memo_csv")
    if up_memo is not None:
        loaded = pd.read_csv(up_memo)
        if {"種別", "キー", "メモ"}.issubset(loaded.columns):
            for _, row in loaded.iterrows():
                kind = str(row["種別"]).strip()
                key = str(row["キー"]).strip()
                memo_txt = str(row["メモ"]).strip()
                if not key or not memo_txt or memo_txt == "nan":
                    continue
                if kind == "選手":
                    player_memos[key] = memo_txt
                elif kind == "モーター":
                    motor_memos[key] = memo_txt
            st.success("備考メモを読み込みました。")
