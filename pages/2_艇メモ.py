from pathlib import Path
import json
import streamlit as st
import streamlit.components.v1 as components

st.set_page_config(page_title="艇メモ (TeiMemo)", layout="wide")

BASE_DIR = Path(__file__).resolve().parent.parent
HTML_PATH = BASE_DIR / "assets" / "teimemo.html"
MASTER_PATH = BASE_DIR / "data" / "fan2504.txt"

st.title("艇メモ (TeiMemo) — 基準値＆節間メモ")

col1, col2, col3 = st.columns([2, 1, 1])
with col1:
    uploaded = st.file_uploader(
        "fan*.txt / teimemo_*.json をアップロード（任意）",
        type=["txt", "json"],
    )
with col2:
    height_px = st.number_input("表示高さ(px)", min_value=600, max_value=2400, value=1120, step=50)
with col3:
    st.caption("マスタ状態")
    if MASTER_PATH.exists():
        st.success(f"{MASTER_PATH.name} 検出済")
    else:
        st.info("HTML内蔵サンプル/取込モード")

boat_colors = [
    ("1", "#F8FAFC", "#0F172A"),
    ("2", "#111827", "#F8FAFC"),
    ("3", "#EF4444", "#FFFFFF"),
    ("4", "#2563EB", "#FFFFFF"),
    ("5", "#FACC15", "#0F172A"),
    ("6", "#16A34A", "#FFFFFF"),
]
legend_html = "".join(
    f'<span style="display:inline-flex;align-items:center;justify-content:center;'
    f'width:26px;height:26px;border-radius:6px;font-weight:800;font-size:12px;'
    f'background:{bg};color:{fg};border:1px solid #475569;margin-right:6px;">{num}</span>'
    for num, bg, fg in boat_colors
)
st.markdown(f"艇色基準: {legend_html}", unsafe_allow_html=True)

if not HTML_PATH.exists():
    st.error(f"HTMLファイルが見つかりません: {HTML_PATH}")
    st.stop()

html_text = HTML_PATH.read_text(encoding="utf-8")

current_race = st.session_state.get("current_race")
if isinstance(current_race, list) and len(current_race) > 0:
    st.success(f"出走表連動中：{len(current_race)}艇を自動表示します")
    race_payload = json.dumps(current_race, ensure_ascii=False)
else:
    race_payload = "null"
    st.caption("※ app.py で出走表を読み込むと、ここに6艇が自動表示されます。")

inject_scripts = []

if uploaded is not None:
    raw = uploaded.getvalue().decode("utf-8", errors="ignore")
    if uploaded.name.endswith(".json"):
        payload = json.dumps(raw)
        inject_scripts.append(f"""
        <script>
          (function() {{
            try {{
              const data = JSON.parse({payload});
              if (Array.isArray(data.racers)) {{
                localStorage.setItem('teimemo_master_v1', JSON.stringify({{
                  period: data.period || '202504',
                  racers: data.racers
                }}));
              }}
              if (data.memos && typeof data.memos === 'object') {{
                localStorage.setItem('teimemo_notes_v1', JSON.stringify(data.memos));
              }}
            }} catch (e) {{ console.error(e); }}
          }})();
        </script>
        """)
    else:
        st.info("fan*.txt は画面内の「fan*.txt 読込」またはドロップゾーンからも取り込めます。")

inject_scripts.append(f"""
<script>
  window.__TEIMEMO_CURRENT_RACE__ = {race_payload};
</script>
""")

html_text = html_text.replace("</body>", "\n".join(inject_scripts) + "\n</body>")

components.html(html_text, height=int(height_px), scrolling=True)

components.html(html_text, height=int(height_px), scrolling=True)
