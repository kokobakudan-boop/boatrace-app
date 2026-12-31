import pandas as pd
import streamlit as st
from logic import calc_scores, judge_race_type, parse_series_avg, suggest_formations, suggest_scenario
from motor_master import (
    extract_text_from_pdf,
    infer_motor_rank,
    load_motors_csv,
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
    (1, "中澤和志", 31, "逃げ", 6.72, 6.77, "1-1-1-1-3-1-4-1", "3952/A1", "F0/L0", 0.14),
    (2, "間野兼礼", 73, "差し", 6.75, 4.79, "3-1-3-1-2-6-1", "4731/B1", "F0/L0", 0.16),
    (3, "宮崎心之介", 36, "まくり差し", 6.68, 6.16, "2-3-1-4-3-4-1", "5368/B1", "F1/L0", 0.17),
    (4, "一瀬明", 64, "まくり", 6.71, 6.06, "1-3-4-1-2-5-3-2", "3641/A1", "F0/L0", 0.17),
    (5, "藤田俊祐", 50, "まくり", 6.80, 5.87, "4-4-1-1-1-3-2", "5226/B1", "F0/L0", 0.16),
    (6, "加藤翔馬", 51, "差し", 6.77, 6.37, "3-2-3-2-2-2-2-2", "4857/A1", "F1/L0", 0.16),
]

st.markdown(
    """
    <style>
    .stApp {
        background: linear-gradient(180deg, #EEF6FC 0%, #F8FAFC 220px, #F8FAFC 100%);
    }
    .kb-hero {
        background: linear-gradient(135deg, #0B2545 0%, #134074 55%, #0E7490 100%);
        color: #FFFFFF;
        padding: 20px 24px;
        border-radius: 16px;
        margin-bottom: 16px;
        box-shadow: 0 10px 24px rgba(11, 37, 69, 0.14);
    }
    .kb-hero-sub {
        display: inline-block;
        background: rgba(255, 255, 255, 0.16);
        border: 1px solid rgba(255, 255, 255, 0.25);
        padding: 3px 10px;
        border-radius: 999px;
        font-size: 12px;
        font-weight: 700;
        letter-spacing: 0.04em;
        margin-bottom: 8px;
    }
    .kb-hero-title {
        font-size: 26px;
        font-weight: 800;
        margin: 0;
        line-height: 1.25;
    }
    .kb-hero-desc {
        margin: 6px 0 0 0;
        font-size: 13px;
        color: #E0F2FE;
    }
    .kb-card {
        background: #FFFFFF;
        border: 1px solid #DCE7F2;
        border-radius: 14px;
        padding: 16px 18px;
        margin-bottom: 12px;
        box-shadow: 0 4px 12px rgba(15, 23, 42, 0.04);
    }
    .kb-judgment-honmei {
        background: linear-gradient(90deg, #ECFEFF 0%, #F0FDF4 100%);
        border-left: 6px solid #0284C7;
        border-top: 1px solid #BAE6FD;
        border-right: 1px solid #BAE6FD;
        border-bottom: 1px solid #BAE6FD;
        border-radius: 12px;
        padding: 14px 18px;
        margin-bottom: 12px;
    }
    .kb-judgment-ana {
        background: linear-gradient(90deg, #FFFBEB 0%, #FFF1F2 100%);
        border-left: 6px solid #E11D48;
        border-top: 1px solid #FECDD3;
        border-right: 1px solid #FECDD3;
        border-bottom: 1px solid #FECDD3;
        border-radius: 12px;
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
    .kb-badge-honmei {
        background: #0284C7;
        color: #FFFFFF;
    }
    .kb-badge-ana {
        background: #E11D48;
        color: #FFFFFF;
    }
    .kb-rank-row {
        background: #FFFFFF;
        border: 1px solid #E2E8F0;
        border-radius: 12px;
        padding: 12px 16px;
        margin-bottom: 8px;
        display: flex;
        justify-content: space-between;
        align-items: center;
        gap: 12px;
    }
    .kb-waku {
        display: inline-flex;
        align-items: center;
        justify-content: center;
        width: 28px;
        height: 28px;
        border-radius: 7px;
        font-weight: 900;
        font-size: 14px;
        border: 1.5px solid #CBD5E1;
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
        margin-right: 6px;
        margin-top: 4px;
    }
    .kb-score-box {
        text-align: right;
        min-width: 96px;
    }
    .kb-score-val {
        font-size: 20px;
        font-weight: 800;
        color: #0F172A;
        line-height: 1.1;
    }
    .kb-score-bar-bg {
        width: 96px;
        height: 6px;
        background: #E2E8F0;
        border-radius: 999px;
        overflow: hidden;
        margin-top: 5px;
    }
    .kb-score-bar-fill {
        height: 100%;
        background: linear-gradient(90deg, #0284C7, #06B6D4);
        border-radius: 999px;
    }
    .kb-formation {
        background: #0F172A;
        color: #F8FAFC;
        border-radius: 12px;
        padding: 14px 18px;
        font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
        font-size: 18px;
        font-weight: 700;
        letter-spacing: 0.04em;
        margin: 8px 0;
    }
    </style>
    """,
    unsafe_allow_html=True,
)


def apply_parsed_entries(
    parsed: list[dict],
    target_venue: str,
    target_race: str,
    master: dict,
    session_motors: dict,
) -> None:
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
        <div class="kb-hero-sub">BOATRACE DAILY NOTE · ALL 24 VENUES</div>
        <div class="kb-hero-title">艇メモ（競艇日和風 予想ノート）</div>
        <div class="kb-hero-desc">公式HPコピペ・モーター評価・今節成績から、本命／穴判定と3連単フォーメーションを即作成</div>
    </div>
    """,
    unsafe_allow_html=True,
)

# コントロールバー
with st.container(border=True):
    col_v, col_r, col_th, col_b = st.columns([2.2, 1.1, 1.5, 1.6])
    venue_idx = col_v.selectbox(
        "開催場（全24場）",
        options=list(range(len(VENUES_24))),
        format_func=lambda i: f"{i + 1:02d} {VENUES_24[i]}",
        index=11,  # 初期値: 12 住之江
    )
    venue = VENUES_24[venue_idx]
    race_no = col_r.selectbox("レース", [f"{i}R" for i in range(1, 13)])
    diff_threshold = col_th.slider("本命判定の差(pt)", min_value=0.0, max_value=30.0, value=10.0, step=1.0)
    bio_enabled = col_b.toggle("バイオ燃料補正", value=True)

base_master = load_motors_csv("data/motors.csv")
session_master = st.session_state.setdefault("session_motors", {})
merged_master = {**base_master, **session_master}

# データ取込
with st.expander("📥 出走表コピペ・PDF・モーター評価の一括取込", expanded=False):
    tab_hp, tab_pdf, tab_motor = st.tabs([
        "公式HPコピペ取込",
        "出走表PDF",
        "モーター評価（セッション内）",
    ])

    with tab_hp:
        st.caption("公式HPの1〜6号艇を全選択コピペして「出走表を反映」を押してください。")
        entry_text = st.text_area(
            "出走表コピペ欄",
            height=170,
            key=f"entry_text_{venue}_{race_no}",
        )
        if st.button("出走表を反映", type="primary", key=f"apply_entry_{venue}_{race_no}"):
            parsed = parse_entry_lines(entry_text)
            if not parsed:
                st.warning("抽出できませんでした。1〜6枠が含まれる出走表テキストを貼り付けてください。")
            else:
                apply_parsed_entries(parsed, venue, race_no, merged_master, session_master)
                st.success(f"{len(parsed)}艇分を反映しました。")
                st.rerun()

    with tab_pdf:
        uploaded_pdf = st.file_uploader(
            "出走表PDFをアップロード（テキスト埋め込みPDF対応）",
            type=["pdf"],
            key=f"pdf_uploader_{venue}_{race_no}",
        )
        extracted_key = f"pdf_text_{venue}_{race_no}"
        if uploaded_pdf is not None:
            try:
                pdf_text = extract_text_from_pdf(uploaded_pdf.getvalue())
                st.session_state[extracted_key] = pdf_text
            except Exception as e:
                st.error(f"PDFの読み込みに失敗しました: {e}")

        pdf_preview = st.text_area(
            "抽出テキスト",
            value=st.session_state.get(extracted_key, ""),
            height=140,
            key=f"pdf_edit_{venue}_{race_no}",
        )
        if st.button("PDF抽出内容から出走表を反映", key=f"apply_pdf_{venue}_{race_no}"):
            parsed = parse_entry_lines(pdf_preview)
            if not parsed:
                st.warning("自動抽出できませんでした。")
            else:
                apply_parsed_entries(parsed, venue, race_no, merged_master, session_master)
                st.success(f"{len(parsed)}艇分を反映しました。")
                st.rerun()

    with tab_motor:
        motor_text = st.text_area(
            "1行に1モーター（例: 8 48.5 伸び◎）",
            height=130,
            key=f"motor_text_{venue}_{race_no}",
        )
        if st.button("モーター評価を反映", key=f"apply_motor_{venue}_{race_no}"):
            parsed_motors = parse_motor_lines(venue, motor_text)
            session_master.update(parsed_motors)
            merged_master = {**base_master, **session_master}
            for w in range(1, 7):
                m_no = st.session_state.get(f"motor_{venue}_{race_no}_{w}")
                if isinstance(m_no, int) and (venue, m_no) in parsed_motors:
                    st.session_state[f"rank_{venue}_{race_no}_{w}"] = infer_motor_rank(
                        merged_master.get((venue, m_no))
                    )
            st.rerun()

# 出走・直前入力
st.markdown(f"### 🚤 {venue_idx + 1:02d} {venue} {race_no} 出走・直前入力")

boats = []
for waku, def_player, def_motor, def_style, def_ex, def_nat, def_series, def_reg, def_fl, def_st in DEFAULTS:
    p_key = f"player_{venue}_{race_no}_{waku}"
    m_key = f"motor_{venue}_{race_no}_{waku}"
    r_key = f"rank_{venue}_{race_no}_{waku}"
    s_key = f"style_{venue}_{race_no}_{waku}"
    e_key = f"ex_{venue}_{race_no}_{waku}"
    n_key = f"nat_{venue}_{race_no}_{waku}"
    sr_key = f"series_{venue}_{race_no}_{waku}"
    reg_key = f"reg_{venue}_{race_no}_{waku}"
    fl_key = f"fl_{venue}_{race_no}_{waku}"
    st_key = f"st_{venue}_{race_no}_{waku}"

    st.session_state.setdefault(p_key, def_player)
    st.session_state.setdefault(m_key, def_motor)
    st.session_state.setdefault(
        r_key,
        infer_motor_rank(merged_master.get((venue, st.session_state[m_key]))),
    )
    st.session_state.setdefault(s_key, def_style)
    st.session_state.setdefault(e_key, def_ex)
    st.session_state.setdefault(n_key, def_nat)
    st.session_state.setdefault(sr_key, def_series)
    st.session_state.setdefault(reg_key, def_reg)
    st.session_state.setdefault(fl_key, def_fl)
    st.session_state.setdefault(st_key, def_st)

    with st.expander(
        f"{waku}号艇：{st.session_state[p_key]}（{st.session_state[reg_key]} / 機{st.session_state[m_key]}）",
        expanded=(waku <= 2),
    ):
        c1, c2, c3, c4 = st.columns([2.2, 1.2, 1.3, 1.5])
        player = c1.text_input("選手", key=p_key)

        prev_motor = st.session_state[m_key]
        motor_no = c2.number_input("モーターNo", min_value=1, max_value=150, step=1, key=m_key)
        if motor_no != prev_motor:
            st.session_state[r_key] = infer_motor_rank(merged_master.get((venue, motor_no)))

        motor_rank = c3.selectbox("機力", RANKS, key=r_key)
        style = c4.selectbox("決まり手", STYLES, key=s_key)

        c5, c6, c7 = st.columns([1.2, 1.2, 3.6])
        ex_time = c5.number_input("展示", min_value=6.40, max_value=7.20, step=0.01, format="%.2f", key=e_key)
        nat_rate = c6.number_input("全国勝率", min_value=1.00, max_value=10.00, step=0.01, format="%.2f", key=n_key)
        series_results = c7.text_input("今節成績", key=sr_key)

        info = merged_master.get((venue, motor_no))
        rate2_txt = f"{info['rate2']:.2f}%" if info and info.get("rate2") is not None else "-"
        st.caption(
            f"{st.session_state[reg_key]} / {st.session_state[fl_key]} / "
            f"平均ST {st.session_state[st_key]:.2f} / モーター2連率 {rate2_txt}"
        )

        boats.append({
            "waku": waku,
            "player": player,
            "motor_no": motor_no,
            "motor_rank": motor_rank,
            "style": style,
            "ex_time": ex_time,
            "nat_rate": nat_rate,
            "series_results": series_results,
            "reg_class": st.session_state[reg_key],
            "fl_text": st.session_state[fl_key],
            "avg_st": st.session_state[st_key],
            "motor_rate2": info.get("rate2") if info else None,
        })

ranked = calc_scores(boats, bio_enabled=bio_enabled)
race_label, race_reason = judge_race_type(ranked, diff_threshold=diff_threshold)
scenario = suggest_scenario(ranked)
formations = suggest_formations(ranked)

st.divider()

# 左右2カラムで「出走一覧」と「予想・買い目」を整理
left_col, right_col = st.columns([1.15, 1.0], gap="large")

with left_col:
    st.markdown("### 📋 出走一覧（取込結果）")
    summary_rows = []
    for b in sorted(boats, key=lambda x: x["waku"]):
        avg_fin = parse_series_avg(b["series_results"])
        summary_rows.append({
            "枠": b["waku"],
            "級別": b["reg_class"],
            "選手": b["player"],
            "F/L": b["fl_text"],
            "ST": f"{b['avg_st']:.2f}",
            "全国": f"{b['nat_rate']:.2f}",
            "機": b["motor_no"],
            "2連率": f"{b['motor_rate2']:.2f}%" if b["motor_rate2"] is not None else "-",
            "今節": b["series_results"],
            "平均": f"{avg_fin:.2f}" if avg_fin is not None else "-",
        })
    st.dataframe(pd.DataFrame(summary_rows), hide_index=True, use_container_width=True)

    st.markdown("### 🎯 3連単フォーメーション案")
    st.markdown(
        f"<div class='kb-card'>"
        f"<div style='font-size:12px;color:#64748B;font-weight:700;'>{formations['pattern']}</div>"
        f"<div class='kb-formation'>{formations['formation_3t']}</div>"
        f"<div style='font-size:12px;color:#475569;'>{formations['note']}</div>"
        f"</div>",
        unsafe_allow_html=True,
    )

with right_col:
    st.markdown("### 🏆 予想ランキング・判定")

    badge_cls = "kb-badge-honmei" if race_label == "本命レース" else "kb-badge-ana"
    box_cls = "kb-judgment-honmei" if race_label == "本命レース" else "kb-judgment-ana"
    st.markdown(
        f"<div class='{box_cls}'>"
        f"<span class='kb-badge {badge_cls}'>{race_label}</span>"
        f"<span style='font-weight:700;color:#0F172A;'>{race_reason}</span>"
        f"<div style='margin-top:8px;font-size:13px;color:#334155;'>💡 {scenario}</div>"
        f"</div>",
        unsafe_allow_html=True,
    )

    max_score = max((b["score"] for b in ranked), default=1.0) or 1.0
    for idx, b in enumerate(ranked, start=1):
        mark = "◎" if idx == 1 else ("○" if idx == 2 else ("▲" if idx == 3 else "△"))
        bg = WAKU_COLORS[b["waku"]]
        fg = "#0F172A" if b["waku"] in (1, 5) else "#FFFFFF"
        avg_fin = parse_series_avg(b["series_results"])
        avg_txt = f"{avg_fin:.2f}着" if avg_fin is not None else "-"
        pct = max(6, min(100, int((b["score"] / max_score) * 100)))

        st.markdown(
            f"<div class='kb-rank-row'>"
            f"<div style='display:flex;align-items:flex-start;'>"
            f"<span class='kb-waku' style='background:{bg};color:{fg};'>{b['waku']}</span>"
            f"<div>"
            f"<div style='font-size:15px;font-weight:800;color:#0F172A;'>{mark} {b['player']}"
            f"<span style='font-size:12px;color:#64748B;font-weight:600;'>（{b['reg_class']}・機{b['motor_no']}）</span></div>"
            f"<div>"
            f"<span class='kb-chip'>機力:{b['motor_rank']}</span>"
            f"<span class='kb-chip'>{b['style']}</span>"
            f"<span class='kb-chip'>展示:{b['ex_time']:.2f} ({b['diff_time']:+.2f})</span>"
            f"<span class='kb-chip'>全国:{b['nat_rate']:.2f}</span>"
            f"<span class='kb-chip'>今節平均:{avg_txt}</span>"
            f"</div>"
            f"</div>"
            f"</div>"
            f"<div class='kb-score-box'>"
            f"<div class='kb-score-val'>{b['score']:.1f}<span style='font-size:11px;color:#64748B;'> pt</span></div>"
            f"<div class='kb-score-bar-bg'><div class='kb-score-bar-fill' style='width:{pct}%;'></div></div>"
            f"</div>"
            f"</div>",
            unsafe_allow_html=True,
        )
