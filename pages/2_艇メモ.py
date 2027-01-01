from pathlib import Path
import json
import streamlit as st
import streamlit.components.v1 as components

st.set_page_config(page_title="艇メモ (TeiMemo)", layout="wide")

BASE_DIR = Path(__file__).resolve().parent.parent
HTML_PATH = BASE_DIR / "assets" / "teimemo.html"
MASTER_PATH = BASE_DIR / "data" / "fan2504.txt"

# app.py と同じ永続ストア／ブリッジJSONを探す（pages/ 配下でも確実に拾う）
STORE_CANDIDATES = [
    BASE_DIR / ".teimemo_store.json",
    Path(".teimemo_store.json"),
    BASE_DIR / "teimemo_bridge_latest.json",
    Path("teimemo_bridge_latest.json"),
]


def load_shared_race_from_disk() -> tuple[list | None, dict | None]:
    for p in STORE_CANDIDATES:
        if not p.exists():
            continue
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            continue
        if isinstance(data, dict):
            race = data.get("current_race")
            if isinstance(race, list) and len(race) > 0:
                meta = {
                    "venue": data.get("venue", ""),
                    "race_no": data.get("race_no", ""),
                    "weather": data.get("weather"),
                    "source": p.name,
                }
                return race, meta
    return None, None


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

# 1. まずセッションを優先、なければ共有JSONから自動復元して常時同期
current_race = st.session_state.get("current_race")
shared_meta = None
if not (isinstance(current_race, list) and len(current_race) > 0):
    disk_race, shared_meta = load_shared_race_from_disk()
    if disk_race:
        current_race = disk_race
        st.session_state["current_race"] = disk_race

if isinstance(current_race, list) and len(current_race) > 0:
    src_label = ""
    if shared_meta and (shared_meta.get("venue") or shared_meta.get("race_no")):
        src_label = f"（{shared_meta.get('venue','')} {shared_meta.get('race_no','')} / {shared_meta.get('source','')}）"
    st.success(f"出走表連動中：{len(current_race)}艇を自動表示します{src_label}")
    race_payload = json.dumps(current_race, ensure_ascii=False)
    meta_payload = json.dumps(shared_meta or {}, ensure_ascii=False)
else:
    race_payload = "null"
    meta_payload = "{}"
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
              if (Array.isArray(data.current_race) && data.current_race.length > 0) {{
                window.__TEIMEMO_CURRENT_RACE__ = data.current_race;
              }}
              window.dispatchEvent(new CustomEvent('teimemo:race-updated', {{ detail: data }}));
            }} catch (e) {{ console.error(e); }}
          }})();
        </script>
        """)
    else:
        st.info("fan*.txt は画面内の「fan*.txt 読込」またはドロップゾーンからも取り込めます。")

inject_scripts.append(f"""
<script>
  window.__TEIMEMO_CURRENT_RACE__ = {race_payload};
  window.__TEIMEMO_RACE_META__ = {meta_payload};
  window.dispatchEvent(new CustomEvent('teimemo:race-updated', {{
    detail: {{
      current_race: window.__TEIMEMO_CURRENT_RACE__,
      meta: window.__TEIMEMO_RACE_META__
    }}
  }}));
</script>
""")

if "</body>" in html_text:
    html_text = html_text.replace("</body>", "\n".join(inject_scripts) + "\n</body>", 1)
else:
    html_text = html_text + "\n" + "\n".join(inject_scripts)

components.html(html_text, height=int(height_px), scrolling=True)
