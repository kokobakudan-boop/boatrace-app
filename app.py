import pandas as pd
import streamlit as st
from logic import (
    calc_scores,
    judge_race_type,
    parse_flying_count,
    parse_series_avg,
    suggest_formations,
    suggest_scenario,
    update_feedback_from_result,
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
    page_title="艇メモ | 競艇日和風 予想ノート",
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
    .kb-fb-plus {
        display: inline-block;
        background: #DCFCE7;
        color: #166534;
        border-radius: 6px;
        padding: 1px 6px;
        font-size: 11px;
        font-weight: 700;
        margin-left: 4px;
    }
    .kb-fb-minus {
        display: inline-block;
        background: #FFEDD5;
        color: #9A3412;
        border-radius: 6px;
        padding: 1px 6px;
        font-size: 11px;
        font-weight: 700;
        margin-left: 4px;
    }
    .kb-rank-row {
        background: #FFFFFF;
        border: 1px solid #DCE7F2;
        border-radius: 13px;
        padding: 12px 16px;
        margin-bottom: 9px;
        display: flex;
        justify-content: space-between;
        align-items: center;
        gap: 12px;
        box-shadow: 0 3px 10px rgba(15, 23, 42, 0.04);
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
        font-size: 21px;
        font-weight: 900;
        color: #0C4A6E;
        line-height: 1.1;
        text-align: right;
    }
    .kb-bar-bg {
        width: 100px;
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
    .kb-formation {
        background: linear-gradient(135deg, #0F172A 0%, #1E293B 100%);
        color: #38BDF8;
        border-radius: 12px;
        padding: 15px 18px;
        font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
        font-size: 19px;
        font-weight: 800;
        letter-spacing: 0.05em;
        margin: 8px 0;
    }
    </style>
    """,
    unsafe_allow_html=True,
)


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
        <div class="kb-hero-title">艇メモ（予想＆直前分析ノート）</div>
        <div class="kb-hero-desc">出走表・F持ち・展示直前情報・過去の結果学習までタブで切り替え</div>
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
feedback_map = st.session_state.setdefault("player_feedback", {})
history_list = st.session_state.setdefault("result_history", [])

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

# タブ構成
tab_pred, tab_entry, tab_choku, tab_learn = st.tabs([
    "🏆 予想・買い目",
    "📋 出走・取込",
    "⏱ 直前情報（展示）",
    "🧠 結果記録・学習",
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
    st.markdown("#### 各艇の個別編集（F/L・平均ST含む）")
    for waku in range(1, 7):
        fl_now = st.session_state[f"fl_{venue}_{race_no}_{waku}"]
        f_cnt = parse_flying_count(fl_now)
        f_mark = f" ⚠️F{f_cnt}" if f_cnt > 0 else ""
        with st.expander(
            f"{waku}号艇：{st.session_state[f'player_{venue}_{race_no}_{waku}']}（{st.session_state[f'reg_{venue}_{race_no}_{waku}']}）{f_mark}",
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
                    # 選手名で一致する枠を探す
                    for w in range(1, 7):
                        cur = st.session_state[f"player_{venue}_{race_no}_{w}"].replace(" ", "")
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

# 現在の全艇データ収集
boats = []
for waku in range(1, 7):
    m_no = st.session_state[f"motor_{venue}_{race_no}_{waku}"]
    info = merged_master.get((venue, m_no))
    boats.append({
        "waku": waku,
        "player": st.session_state[f"player_{venue}_{race_no}_{waku}"],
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
    })

ranked = calc_scores(
    boats,
    bio_enabled=bio_enabled,
    f_penalty_enabled=f_penalty_enabled,
    feedback_map=feedback_map,
)
race_label, race_reason = judge_race_type(ranked, diff_threshold=diff_threshold)
scenario = suggest_scenario(ranked)
formations = suggest_formations(ranked)

# --- タブ1: 予想・買い目 ---
with tab_pred:
    left_col, right_col = st.columns([1.05, 1.15], gap="large")

    with left_col:
        st.markdown(f"#### 📋 {venue} {race_no} 出走一覧")
        rows = []
        for b in sorted(boats, key=lambda x: x["waku"]):
            f_cnt = parse_flying_count(b["fl_text"])
            fl_disp = f"⚠{b['fl_text']}" if f_cnt > 0 else b["fl_text"]
            avg_fin = parse_series_avg(b["series_results"])
            rows.append({
                "枠": b["waku"],
                "選手": b["player"],
                "F/L": fl_disp,
                "ST": f"{b['avg_st']:.2f}",
                "展示": f"{b['ex_time']:.2f}",
                "ﾁﾙﾄ": f"{b['tilt']:+.1f}",
                "全国": f"{b['nat_rate']:.2f}",
                "機": b["motor_no"],
                "平均": f"{avg_fin:.2f}" if avg_fin is not None else "-",
            })
        st.dataframe(pd.DataFrame(rows), hide_index=True, use_container_width=True)

        st.markdown("#### 🎯 3連単フォーメーション案")
        st.markdown(
            f"<div class='kb-card'>"
            f"<div style='font-size:12px;color:#475569;font-weight:700;'>{formations['pattern']}</div>"
            f"<div class='kb-formation'>{formations['formation_3t']}</div>"
            f"<div style='font-size:12px;color:#475569;'>{formations['note']}</div>"
            f"</div>",
            unsafe_allow_html=True,
        )

    with right_col:
        st.markdown("#### 🏆 予想ランキング・判定")
        b_cls = "kb-b-honmei" if race_label == "本命レース" else "kb-b-ana"
        box_cls = "kb-honmei" if race_label == "本命レース" else "kb-ana"
        st.markdown(
            f"<div class='{box_cls}'>"
            f"<span class='kb-badge {b_cls}'>{race_label}</span>"
            f"<span style='font-weight:800;color:#0F172A;'>{race_reason}</span>"
            f"<div style='margin-top:6px;font-size:13px;color:#334155;'>💡 {scenario}</div>"
            f"</div>",
            unsafe_allow_html=True,
        )

        max_score = max((b["score"] for b in ranked), default=1.0) or 1.0
        for idx, b in enumerate(ranked, start=1):
            mark = "◎" if idx == 1 else ("○" if idx == 2 else ("▲" if idx == 3 else "△"))
            bg = WAKU_COLORS[b["waku"]]
            fg = "#0F172A" if b["waku"] in (1, 5) else "#FFFFFF"
            pct = max(8, min(100, int((b["score"] / max_score) * 100)))
            f_html = f"<span class='kb-f-alert'>⚠ F{b['f_count']}持ち</span>" if b["f_count"] > 0 else ""
            fb_html = ""
            if b["fb_score"] > 0:
                fb_html = f"<span class='kb-fb-plus'>学習+{b['fb_score']:.1f}</span>"
            elif b["fb_score"] < 0:
                fb_html = f"<span class='kb-fb-minus'>学習{b['fb_score']:.1f}</span>"

            st.markdown(
                f"<div class='kb-rank-row'>"
                f"<div style='display:flex;align-items:flex-start;'>"
                f"<span class='kb-waku' style='background:{bg};color:{fg};'>{b['waku']}</span>"
                f"<div>"
                f"<div style='font-size:15px;font-weight:800;color:#0F172A;'>{mark} {b['player']}"
                f"<span style='font-size:12px;color:#64748B;font-weight:600;'>（{b['reg_class']}）</span>"
                f"{f_html}{fb_html}</div>"
                f"<div>"
                f"<span class='kb-chip'>{b['fl_text']} / ST{b['avg_st']:.2f}</span>"
                f"<span class='kb-chip'>展示:{b['ex_time']:.2f} ({b['diff_time']:+.2f})</span>"
                f"<span class='kb-chip'>ﾁﾙﾄ:{b['tilt']:+.1f}</span>"
                f"<span class='kb-chip'>機{b['motor_no']}・{b['motor_rank']}</span>"
                f"</div>"
                f"</div>"
                f"</div>"
                f"<div>"
                f"<div class='kb-score-val'>{b['score']:.1f}<span style='font-size:11px;color:#64748B;'> pt</span></div>"
                f"<div class='kb-bar-bg'><div class='kb-bar-fill' style='width:{pct}%;'></div></div>"
                f"</div>"
                f"</div>",
                unsafe_allow_html=True,
            )

# --- タブ4: 結果記録・学習 ---
with tab_learn:
    st.markdown("#### 実際の着順を記録して、次の同じ選手の予想スコアに自動反映")
    st.caption("予想より上振れした選手は＋補正、下振れした選手は−補正が蓄積されます（最大±15pt）。")

    res_cols = st.columns(3)
    r1 = res_cols[0].selectbox("1着（艇番）", [1, 2, 3, 4, 5, 6], index=0, key=f"r1_{venue}_{race_no}")
    r2 = res_cols[1].selectbox("2着（艇番）", [1, 2, 3, 4, 5, 6], index=1, key=f"r2_{venue}_{race_no}")
    r3 = res_cols[2].selectbox("3着（艇番）", [1, 2, 3, 4, 5, 6], index=2, key=f"r3_{venue}_{race_no}")

    if st.button("この結果を記録して学習を更新", type="primary", key=f"save_res_{venue}_{race_no}"):
        if len({r1, r2, r3}) < 3:
            st.warning("1着・2着・3着はすべて異なる艇番を選んでください。")
        else:
            rest = [w for w in [1, 2, 3, 4, 5, 6] if w not in (r1, r2, r3)]
            new_fb = update_feedback_from_result(ranked, [r1, r2, r3] + rest, feedback_map, step=2.0)
            st.session_state["player_feedback"] = new_fb
            history_list.append({
                "場": venue,
                "R": race_no,
                "結果": f"{r1}-{r2}-{r3}",
                "予想1位": ranked[0]["waku"],
                "的中": "◎" if ranked[0]["waku"] == r1 else "×",
            })
            st.success(f"{venue} {race_no} の結果（{r1}-{r2}-{r3}）を学習しました。")
            st.rerun()

    if feedback_map:
        st.markdown("##### 現在の選手別 学習補正値")
        fb_df = pd.DataFrame(
            [{"選手": k, "補正(pt)": v} for k, v in sorted(feedback_map.items(), key=lambda x: x[1], reverse=True)]
        )
        st.dataframe(fb_df, hide_index=True, use_container_width=True)
        st.download_button(
            "学習データ(CSV)を保存",
            data=fb_df.to_csv(index=False).encode("utf-8-sig"),
            file_name="player_feedback.csv",
            mime="text/csv",
        )

    up_fb = st.file_uploader("保存した学習データ(CSV)を読み込む", type=["csv"], key="up_fb_csv")
    if up_fb is not None:
        loaded = pd.read_csv(up_fb)
        if {"選手", "補正(pt)"}.issubset(loaded.columns):
            st.session_state["player_feedback"] = dict(zip(loaded["選手"], loaded["補正(pt)"]))
            st.success("学習データを読み込みました。")

    if history_list:
        st.markdown("##### 記録したレース履歴")
        st.dataframe(pd.DataFrame(history_list), hide_index=True, use_container_width=True)
