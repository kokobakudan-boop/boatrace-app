import csv
import re
from pathlib import Path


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


def parse_entry_lines(text: str) -> list[dict]:
    """例: '1 山田太郎 12' や '3, 佐藤花子, 8' を抽出"""
    entries = []
    for line in text.splitlines():
        m = re.match(
            r"^\s*([1-6])(?:号艇)?[\s,、]+([^\s,、]+)[\s,、]+(\d{1,3})\s*$",
            line.strip(),
        )
        if not m:
            continue
        entries.append({
            "waku": int(m.group(1)),
            "player": m.group(2).strip(),
            "motor_no": int(m.group(3)),
        })
    return entries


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
