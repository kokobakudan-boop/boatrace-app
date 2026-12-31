import streamlit as st
from logic import calc_scores, suggest_scenario, suggest_formations
st.set_page_config(page_title="My Boatrace Memo", layout="centered")

WAKU_COLORS = {
    1: "#FFFFFF",
    2: "#222222",
    3: "#E53935",
    4: "#1E88E5",
    5: "#FDD835",
    6: "#43A047",
}

st.title("艇メモ（自分用予想アプリ）")
col_v, col_r, col_b = st.columns([2, 1, 2])
venue = col_v.selectbox("場", ["戸田", "住之江", "大村", "平和島", "丸亀"])
race_no = col_r.selectbox("R", [f"{i}R" for i in range(1, 13)])
bio_enabled = col_b.toggle("バイオ燃料補正", value=True)

defaults = [
    (1, 12, "上位", "逃げ", 6.72),
    (2, 24, "中堅", "差し", 6.75),
    (3, 8,  "上位", "まくり差し", 6.68),
    (4, 31, "中堅", "まくり", 6.71),
    (5, 45, "下位", "まくり差し", 6.80),
    (6, 19, "下位", "差し", 6.78),
]

boats = []
st.subheader(f"{venue} {race_no} 出走・直前入力")

for waku, d_motor, d_rank, d_style, d_time in defaults:
    with st.expander(f"{waku}号艇", expanded=(waku <= 3)):
        c1, c2, c3, c4 = st.columns(4)
        motor_no = c1.number_input("モーターNo", 1, 99, d_motor, key=f"m_{waku}")
        motor_rank = c2.selectbox("機力", ["上位", "中堅", "下位"], index=["上位", "中堅", "下位"].index(d_rank), key=f"r_{waku}")
        style = c3.selectbox("決まり手", ["逃げ", "差し", "まくり差し", "まくり"], index=["逃げ", "差し", "まくり差し", "まくり"].index(d_style), key=f"s_{waku}")
        ex_time = c4.number_input("展示", 6.50, 7.20, d_time, step=0.01, format="%.2f", key=f"t_{waku}")
        boats.append({
            "waku": waku,
            "motor_no": motor_no,
            "motor_rank": motor_rank,
            "style": style,
            "ex_time": ex_time,
        })

ranked = calc_scores(boats, bio_enabled=bio_enabled)

st.divider()
st.subheader("予想ランキング")
st.info(suggest_scenario(ranked))

marks = ["◎", "○", "▲", "△", "☆", ""]
for idx, b in enumerate(ranked):
    bg = WAKU_COLORS[b["waku"]]
    fg = "#111111" if b["waku"] in (1, 5) else "#FFFFFF"
    st.markdown(
        f"""
        <div style="display:flex;align-items:center;justify-content:space-between;
                    padding:10px 12px;margin-bottom:6px;border-radius:8px;
                    border:1px solid #ddd;background:#fafafa;">
          <div style="display:flex;align-items:center;gap:10px;">
            <span style="display:inline-block;width:28px;height:28px;line-height:28px;
                         text-align:center;border-radius:6px;font-weight:700;
                         background:{bg};color:{fg};border:1px solid #ccc;">{b['waku']}</span>
            <div>
              <b>{marks[idx]} {b['waku']}号艇</b>（機{b['motor_no']}・{b['motor_rank']}）<br>
              <small>{b['style']} / 展示 {b['ex_time']:.2f}（差 +{b['diff_time']:.2f}）</small>
            </div>
          </div>
          <div style="font-size:1.1rem;font-weight:700;">{b['score']} pt</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    from logic import calc_scores, suggest_scenario, suggest_formations

# ...（中略）...

plan = suggest_formations(ranked)
st.markdown(
    f"""
    <div style="padding:12px;border-radius:8px;border:1px solid #ccc;background:#f4f7fb;margin-bottom:12px;">
      <div style="font-size:0.85rem;color:#555;">買い目案（{plan['pattern']}）</div>
      <div style="font-size:1.25rem;font-weight:700;margin:4px 0;">3連単：{plan['formation_3t']}</div>
      <div style="font-size:0.85rem;color:#333;">{plan['note']}</div>
    </div>
    """,
    unsafe_allow_html=True,
)
