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

st.set_page_config(page_title="My Boatrace Memo", layout="centered")

WAKU_COLORS = {
    1: "#FFFFFF",
    2: "#222222",
    3: "#E53935",
    4: "#1E88E5",
    5: "#FDD835",
    6: "#43A047",
}

VENUES = ["戸田", "住之江", "大村", "平和島", "丸亀"]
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


st.title("艇メモ（自分用予想アプリ）")

col_v, col_r, col_b = st.columns([2, 1, 2])
venue = col_v.selectbox("場", VENUES)
race_no = col_r.selectbox("R", [f"{i}R" for i in range(1, 13)])
bio_enabled = col_b.toggle("バイオ燃料補正", value=True)

base_master = load_motors_csv("data/motors.csv")
session_master = st.session_state.setdefault("session_motors", {})
merged_master = {**base_master, **session_master}

with st.expander("出走表コピペ・PDF・モーター評価の取込", expanded=False):
    tab_hp, tab_pdf, tab_motor = st.tabs([
        "公式HPコピペ取込",
        "出走表PDF",
        "モーター評価（セッション内）",
    ])

    with tab_hp:
        st.caption("公式HPの1〜6号艇をそのまま全選択コピペして「出走表を反映」を押してください。")
        entry_text = st.text_area(
            "出走表コピペ欄",
            height=180,
            key=f"entry_text_{venue}_{race_no}",
        )
        if st.button("出走表を反映", key=f"apply_entry_{venue}_{race_no}"):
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
            height=150,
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

st.subheader(f"{venue} {race_no} 出走・直前入力")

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

    with st.expander(f"{waku}号艇：{st.session_state[p_key]}（{st.session_state[reg_key]}）", expanded=(waku <= 3)):
        c1, c2, c3, c4 = st.columns([2, 1.2, 1.3, 1.5])
        player = c1.text_input("選手", key=p_key)

        prev_motor = st.session_state[m_key]
        motor_no = c2.number_input("モーターNo", min_value=1, max_value=150, step=1, key=m_key)
        if motor_no != prev_motor:
            st.session_state[r_key] = infer_motor_rank(merged_master.get((venue, motor_no)))

        motor_rank = c3.selectbox("機力", RANKS, key=r_key)
        style = c4.selectbox("決まり手", STYLES, key=s_key)

        c5, c6, c7 = st.columns([1.3, 1.3, 3.4])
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
race_label, race_reason = judge_race_type(ranked)
scenario = suggest_scenario(ranked)
formations = suggest_formations(ranked)

st.divider()
st.subheader("出走一覧（取込結果）")
summary_rows = []
for b in sorted(boats, key=lambda x: x["waku"]):
    avg_fin = parse_series_avg(b["series_results"])
    summary_rows.append({
        "枠": b["waku"],
        "登録/級": b["reg_class"],
        "選手": b["player"],
        "F/L": b["fl_text"],
        "ST": f"{b['avg_st']:.2f}",
        "全国": f"{b['nat_rate']:.2f}",
        "機": b["motor_no"],
        "2連率": f"{b['motor_rate2']:.2f}%" if b["motor_rate2"] is not None else "-",
        "今節成績": b["series_results"],
        "平均着": f"{avg_fin:.2f}" if avg_fin is not None else "-",
    })
st.dataframe(pd.DataFrame(summary_rows), hide_index=True, use_container_width=True)

st.subheader("予想ランキング")

if race_label == "本命レース":
    st.success(f"【{race_label}】{race_reason}")
else:
    st.warning(f"【{race_label}】{race_reason}")

st.info(scenario)

for idx, b in enumerate(ranked, start=1):
    mark = "◎" if idx == 1 else ("○" if idx == 2 else ("▲" if idx == 3 else "△"))
    bg = WAKU_COLORS[b["waku"]]
    fg = "#111111" if b["waku"] in (1, 5) else "#FFFFFF"
    avg_txt = f"平均{b['avg_finish']:.2f}着" if b.get("avg_finish") is not None else "今節-"
    st.markdown(
        f"<div style='display:flex;justify-content:space-between;align-items:center;"
        f"padding:10px 14px;border:1px solid #ddd;border-radius:8px;margin-bottom:6px;'>"
        f"<div><span style='background:{bg};color:{fg};padding:2px 8px;border-radius:4px;"
        f"font-weight:bold;margin-right:8px;'>{b['waku']}</span>"
        f"<b>{mark} {b['player']}（{b['waku']}号艇・機{b['motor_no']}・{b['motor_rank']}）</b><br>"
        f"<small>{b['style']} / 展示 {b['ex_time']:.2f}（差 {b['diff_time']:+.2f}） / "
        f"全国 {b['nat_rate']:.2f} / 今節 {b['series_results']}（{avg_txt}）</small></div>"
        f"<div style='font-weight:bold;'>{b['score']:.1f} pt</div></div>",
        unsafe_allow_html=True,
    )

st.subheader("3連単フォーメーション案")
st.write(f"**パターン:** {formations['pattern']}")
st.code(formations["formation_3t"], language="text")
st.caption(formations["note"])
