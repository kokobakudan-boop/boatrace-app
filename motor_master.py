import csv
import io
import re
from pathlib import Path

from pypdf import PdfReader


def load_motors_csv(path: str = "data/motors.csv") -> dict[tuple[str, int], dict]:
    p = Path(path)
    master: dict[tuple[str, int], dict] = {}
    if not p.exists():
        return master

    with p.open("r", encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            venue = (row.get("venue") or "").strip()
            motor_raw = (row.get("motor_no") or "").strip()
            if not venue or not motor_raw.isdigit():
                continue
            motor_no = int(motor_raw)
            master[(venue, motor_no)] = {
                "rate2": _to_float(row.get("rate2")),
                "rate3": _to_float(row.get("rate3")),
                "memo": (row.get("memo") or "").strip(),
                "updated_at": (row.get("updated_at") or "").strip(),
            }
    return master


def infer_motor_rank(
    info: dict | None,
    *,
    high_rate2: float = 40.0,
    low_rate2: float = 28.0,
    override_rank: str | None = None,
) -> str:
    if override_rank in {"上位", "中堅", "下位"}:
        return override_rank
    if not info:
        return "中堅"
    rate2 = info.get("rate2")
    if rate2 is not None:
        if rate2 >= high_rate2:
            return "上位"
        if rate2 < low_rate2:
            return "下位"
    memo = info.get("memo", "")
    if any(k in memo for k in ("◎", "節イチ", "抜けてる")):
        return "上位"
    if any(k in memo for k in ("劣勢", "ワースト", "苦戦")):
        return "下位"
    return "中堅"


def parse_motor_lines(venue: str, text: str) -> dict[tuple[str, int], dict]:
    """例: '8 48.5 伸び◎' や '12, 42.1, 出足○' を抽出"""
    parsed: dict[tuple[str, int], dict] = {}
    for line in text.splitlines():
        m = re.match(
            r"^\s*(\d{1,3})[\s,、/]+(\d{1,2}(?:\.\d+)?)(?:[\s,、/]+(.*))?$",
            line.strip(),
        )
        if not m:
            continue
        motor_no = int(m.group(1))
        parsed[(venue, motor_no)] = {
            "rate2": float(m.group(2)),
            "rate3": None,
            "memo": (m.group(3) or "").strip(),
            "updated_at": "session",
        }
    return parsed


def _clean_player_name(raw: str) -> str:
    name = re.sub(r"[A-Z]\d|F\d|L\d", "", raw)
    name = re.sub(r"\s+", "", name).strip()
    return name


def parse_entry_lines(text: str) -> list[dict]:
    """
    以下をまとめて抽出する:
    - 整形済み6行: '1 寺田千恵 14' / '3, 樋口由加里, 15'
    - 公式HP出走表ページのコピペ（タブ/空白/改行混在）
    - 任意オプションの展示タイム（末尾に 6.72 のような値があれば ex_time に入れる）
    """
    entries: list[dict] = []
    seen_wakus: set[int] = set()

    normalized = re.sub(r"\u3000", " ", text)
    lines = [ln.strip() for ln in normalized.splitlines() if ln.strip()]

    # 1) 1行完結パターン（整形6行・CSV風・簡易行）
    for line in lines:
        m = re.match(
            r"^\s*([1-6])(?:号艇)?[\s,、/]+([^\s,、/0-9]{1,12})[\s,、/]+(\d{1,3})(?:[\s,、/]+(6\.\d{2}|7\.\d{2}))?\s*$",
            line,
        )
        if m:
            waku = int(m.group(1))
            if waku in seen_wakus:
                continue
            seen_wakus.add(waku)
            item = {
                "waku": waku,
                "player": _clean_player_name(m.group(2)),
                "motor_no": int(m.group(3)),
            }
            if m.group(4):
                item["ex_time"] = float(m.group(4))
            entries.append(item)

    if len(entries) >= 6:
        entries.sort(key=lambda x: x["waku"])
        return entries

    # 2) 公式HPコピペ向け：枠番行または先頭数字を起点にブロック走査
    for idx, line in enumerate(lines):
        m_waku = re.match(r"^([1-6])(?:\s|$)", line)
        if not m_waku:
            continue
        waku = int(m_waku.group(1))
        if waku in seen_wakus:
            continue

        window = " ".join(lines[idx : idx + 6])
        # 登番(4桁) + 選手名 + モーター番号(1〜3桁) + 2連率(%) の並びを探す
        m_hp = re.search(
            r"\b\d{4}\b\s*([^\d\n]{2,14}?)\s+(?:A1|A2|B1|B2)?[\s\d./-]*?(\d{1,3})\s+\d{1,2}\.\d{1,2}",
            window,
        )
        if m_hp:
            player = _clean_player_name(m_hp.group(1))
            motor_no = int(m_hp.group(2))
            if player and 1 <= motor_no <= 150:
                seen_wakus.add(waku)
                item = {"waku": waku, "player": player, "motor_no": motor_no}
                m_ex = re.search(r"\b(6\.\d{2}|7\.\d{2})\b", window)
                if m_ex:
                    item["ex_time"] = float(m_ex.group(1))
                entries.append(item)

    entries.sort(key=lambda x: x["waku"])
    return entries


def extract_text_from_pdf(file_bytes: bytes) -> str:
    """PDFバイト列から全ページのテキストを抽出する"""
    reader = PdfReader(io.BytesIO(file_bytes))
    pages = []
    for page in reader.pages:
        txt = page.extract_text() or ""
        if txt.strip():
            pages.append(txt)
    return "\n".join(pages)


def _to_float(val: str | None) -> float | None:
    if val is None:
        return None
    s = val.strip().replace("%", "")
    if not s:
        return None
    try:
        return float(s)
    except ValueError:
        return None
