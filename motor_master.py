import csv
import io
import re
import unicodedata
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
    parsed: dict[tuple[str, int], dict] = {}
    for line in text.splitlines():
        m = re.match(
            r"^\s*(\d{1,3})[\s,、/]+(\d{1,2}(?:\.\d+)?)(?:[\s,、/]+(.*))?$",
            unicodedata.normalize("NFKC", line).strip(),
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
    name = unicodedata.normalize("NFKC", raw)
    name = re.sub(r"[A-Z]\d|F\d|L\d", "", name)
    name = re.sub(r"\s+", "", name).strip()
    return name


def _extract_finish_series(lines: list[str], start_idx: int, end_idx: int) -> str:
    for k in range(start_idx, end_idx):
        cells = [c.strip() for c in lines[k].split("\t")]
        non_empty = [c for c in cells if c != ""]
        if len(non_empty) >= 3 and all(re.fullmatch(r"[1-6]", c) for c in non_empty):
            return "-".join(non_empty)
    return ""


def _parse_tabbed_boatrace_hp(lines: list[str]) -> list[dict]:
    entries: list[dict] = []
    seen_wakus: set[int] = set()

    waku_indices: list[tuple[int, int]] = []
    for idx, line in enumerate(lines):
        if re.fullmatch(r"[1-6]", line.strip()):
            w = int(line.strip())
            if w not in seen_wakus and idx + 2 < len(lines):
                if any(
                    re.search(r"\b\d{4}\s*/\s*[AB][12]\b", lines[k])
                    for k in range(idx + 1, min(idx + 5, len(lines)))
                ):
                    seen_wakus.add(w)
                    waku_indices.append((idx, w))

    for pos, (start_idx, waku) in enumerate(waku_indices):
        end_idx = waku_indices[pos + 1][0] if pos + 1 < len(waku_indices) else len(lines)
        block_lines = lines[start_idx:end_idx]

        reg_line_idx = next(
            (k for k, ln in enumerate(block_lines) if re.search(r"\b\d{4}\s*/\s*[AB][12]\b", ln)),
            None,
        )
        if reg_line_idx is None or reg_line_idx + 1 >= len(block_lines):
            continue

        reg_match = re.search(r"\b(\d{4}\s*/\s*[AB][12])\b", block_lines[reg_line_idx])
        reg_class = reg_match.group(1).replace(" ", "") if reg_match else ""
        player = _clean_player_name(block_lines[reg_line_idx + 1])
        if not player:
            continue

        block_text = "\t".join(block_lines)
        fl_match = re.search(r"\b(F\d+)\b.*?\b(L\d+)\b", block_text)
        fl_text = f"{fl_match.group(1)}/{fl_match.group(2)}" if fl_match else "F0/L0"

        m_stats = re.search(
            r"F\d+\s*\t+\s*L\d+\s*\t+\s*([0-9.]+)\s*\t+"
            r"([0-9.]+)\s*\t+[0-9.]+\s*\t+[0-9.]+\s*\t+"
            r"[0-9.]+\s*\t+[0-9.]+\s*\t+[0-9.]+\s*\t+"
            r"(\d{1,3})\s*\t+([0-9.]+)",
            block_text,
        )
        series_results = _extract_finish_series(block_lines, reg_line_idx + 2, len(block_lines))

        entries.append({
            "waku": waku,
            "player": player,
            "motor_no": int(m_stats.group(3)) if m_stats else 1,
            "reg_class": reg_class,
            "fl_text": fl_text,
            "avg_st": _to_float(m_stats.group(1)) if m_stats else None,
            "nat_rate": _to_float(m_stats.group(2)) if m_stats else None,
            "motor_rate2": _to_float(m_stats.group(4)) if m_stats else None,
            "series_results": series_results,
        })

    entries.sort(key=lambda x: x["waku"])
    return entries


def parse_entry_lines(text: str) -> list[dict]:
    normalized = unicodedata.normalize("NFKC", text)
    lines = [ln.strip(" \r") for ln in normalized.splitlines() if ln.strip()]

    hp_entries = _parse_tabbed_boatrace_hp(lines)
    if len(hp_entries) >= 4:
        return hp_entries

    entries: list[dict] = []
    seen_wakus: set[int] = set()
    for line in lines:
        parts = [p for p in re.split(r"[\s,、]+", line.strip()) if p]
        if len(parts) >= 3 and re.fullmatch(r"[1-6](?:号艇)?", parts[0]):
            waku = int(parts[0][0])
            motor_token = parts[2]
            if waku in seen_wakus or not motor_token.isdigit():
                continue
            item: dict = {
                "waku": waku,
                "player": _clean_player_name(parts[1]),
                "motor_no": int(motor_token),
            }
            if len(parts) >= 4:
                val = _to_float(parts[3])
                if val is not None and 1.0 <= val <= 10.0:
                    item["nat_rate"] = val
            if len(parts) >= 5:
                val2 = _to_float(parts[4])
                if val2 is not None and 0.0 <= val2 <= 100.0:
                    item["motor_rate2"] = val2
            if len(parts) >= 6:
                item["series_results"] = parts[5]
            seen_wakus.add(waku)
            entries.append(item)

    entries.sort(key=lambda x: x["waku"])
    return entries


def parse_chokuzen_text(text: str) -> list[dict]:
    """
    展示後の直前情報コピペを解析する。
    例:
    中澤 和志	52.0kg	6.77	-0.5
    2	間野 兼礼	52.2kg	6.78	-0.5
    """
    normalized = unicodedata.normalize("NFKC", text)
    results: list[dict] = []
    seen_wakus: set[int] = set()

    for idx, raw_line in enumerate(normalized.splitlines()):
        line = raw_line.strip()
        if not line:
            continue
        # 体重(kg) + 展示タイム(6.xx / 7.xx) + チルト(-0.5〜3.0) を含む行を拾う
        m = re.search(
            r"(?:^([1-6])\s+)?([^\d\t]+?)\s+(\d{2}\.\d)kg\s+(6\.\d{2}|7\.\d{2})\s+(-?\d(?:\.\d)?)",
            line,
        )
        if not m:
            continue

        waku_str, player_raw, weight_str, ex_str, tilt_str = m.groups()
        waku = int(waku_str) if waku_str else (1 if idx == 0 and 1 not in seen_wakus else None)
        if waku is not None and waku not in seen_wakus:
            seen_wakus.add(waku)

        results.append({
            "waku": waku,
            "player": _clean_player_name(player_raw),
            "weight": float(weight_str),
            "ex_time": float(ex_str),
            "tilt": float(tilt_str),
        })

    return results


def extract_text_from_pdf(file_bytes: bytes) -> str:
    reader = PdfReader(io.BytesIO(file_bytes))
    pages = [page.extract_text() or "" for page in reader.pages]
    return "\n".join(p for p in pages if p.strip())


def _to_float(val: str | None) -> float | None:
    if val is None:
        return None
    s = unicodedata.normalize("NFKC", val).strip().replace("%", "")
    if not s:
        return None
    try:
        return float(s)
    except ValueError:
        return None
