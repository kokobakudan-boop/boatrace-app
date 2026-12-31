from __future__ import annotations

import re
from venue_stats_2026 import apply_venue_stats_bias

VENUE_BASE_NIGE = {
    "大村": 0.63,
    "徳山": 0.61,
    "下関": 0.59,
    "芦屋": 0.59,
    "住之江": 0.58,
    "尼崎": 0.57,
    "若松": 0.57,
    "唐津": 0.56,
    "児島": 0.55,
    "丸亀": 0.55,
    "福岡": 0.54,
    "蒲郡": 0.54,
    "多摩川": 0.54,
    "浜名湖": 0.53,
    "津": 0.53,
    "宮島": 0.53,
    "桐生": 0.52,
    "びわこ": 0.52,
    "三国": 0.51,
    "鳴門": 0.50,
    "常滑": 0.50,
    "平和島": 0.48,
    "戸田": 0.47,
    "江戸川": 0.45,
}

RANK_BONUS = {
    "上位": 7.5,
    "中堅": 0.0,
    "下位": -7.0,
}

STYLE_BONUS = {
    "逃げ": 3.0,
    "差し": 1.5,
    "まくり差し": 2.0,
    "まくり": 2.5,
}


def parse_flying_count(fl_text: str) -> int:
    if not fl_text:
        return 0
    m = re.search(r"F\s*([0-9]+)", str(fl_text), flags=re.IGNORECASE)
    if m:
        return int(m.group(1))
    return 0


def parse_series_avg(series_text: str) -> float | None:
    if not series_text:
        return None
    nums = [int(x) for x in re.findall(r"\b([1-6])\b", str(series_text))]
    if not nums:
        return None
    return sum(nums) / len(nums)


def parse_ex_st_value(ex_st_text: str) -> tuple[bool, float | None]:
    """展示ST文字列を (is_flying, abs_value) に変換する。例: 'F.01' -> (True, 0.01), '.09' -> (False, 0.09)"""
    if not ex_st_text:
        return False, None
    s = str(ex_st_text).strip().upper()
    is_f = s.startswith("F")
    m = re.search(r"(\d*\.?\d+)", s)
    if not m:
        return is_f, None
    val = float(m.group(1))
    if val >= 1.0:
        val = val / 100.0
    return is_f, val


def _score_ex_time(ex_time: float, best_ex: float) -> float:
    diff = ex_time - best_ex
    if diff <= 0.0:
        return 8.0
    if diff <= 0.02:
        return 5.5
    if diff <= 0.05:
        return 2.5
    if diff <= 0.09:
        return 0.0
    return -3.5


def _score_zenken(zenken_time: float | None, best_zenken: float | None) -> float:
    if zenken_time is None or best_zenken is None:
        return 0.0
    diff = zenken_time - best_zenken
    if diff <= 0.0:
        return 4.5
    if diff <= 0.02:
        return 2.5
    if diff <= 0.05:
        return 0.5
    if diff <= 0.09:
        return -1.0
    return -2.5


def _score_avg_st(avg_st: float, course: int) -> tuple[float, str]:
    ideal = 0.14 if course <= 2 else 0.15
    diff = abs(avg_st - ideal)
    tag = ""
    if avg_st <= 0.12:
        tag = "ST早"
        pts = 5.5
    elif diff <= 0.02:
        pts = 4.0
    elif diff <= 0.04:
        pts = 1.5
    else:
        tag = "ST遅"
        pts = -2.5
    return pts, tag


def _score_ex_st(ex_st_text: str) -> tuple[float, str]:
    is_f, val = parse_ex_st_value(ex_st_text)
    if val is None:
        return 0.0, ""
    if is_f:
        return -4.0, f"展F{val:.2f}"
    if val <= 0.05:
        return 4.5, "展ST良"
    if val <= 0.12:
        return 2.5, ""
    if val <= 0.18:
        return 0.5, ""
    return -2.0, "展ST遅"


def calc_scores(
    boats: list[dict],
    venue: str,
    wind_dir: str = "なし",
    wind_speed: float = 0.0,
    bio_enabled: bool = True,
    f_penalty_enabled: bool = False,
    best_zenken: float | None = None,
) -> list[dict]:
    if not boats:
        return []

    ex_times = [float(b.get("ex_time", 6.85)) for b in boats]
    best_ex = min(ex_times) if ex_times else 6.85

    base_nige = VENUE_BASE_NIGE.get(venue, 0.54)
    scored: list[dict] = []

    for b in boats:
        waku = int(b.get("waku", 1))
        course = int(b.get("course", waku))
        nat_rate = float(b.get("nat_rate", 5.0))
        avg_st = float(b.get("avg_st", 0.16))
        ex_time = float(b.get("ex_time", 6.85))
        tilt = float(b.get("tilt", 0.0))
        weight = float(b.get("weight", 53.0))
        motor_rank = str(b.get("motor_rank", "中堅"))
        style = str(b.get("style", "差し"))
        fl_text = str(b.get("fl_text", "F0/L0"))
        series_text = str(b.get("series_results", ""))
        ex_st_text = str(b.get("ex_st", ".15"))
        zenken_time = b.get("zenken_time")

        f_count = parse_flying_count(fl_text)
        series_avg = parse_series_avg(series_text)

        # 基礎点（枠・コース）
        course_base = {1: 58.0, 2: 47.0, 3: 45.0, 4: 43.0, 5: 37.0, 6: 31.0}.get(course, 35.0)
        if course == 1:
            course_base += (base_nige - 0.54) * 35.0

        # 全国勝率・機力・決まり手
        nat_pts = (nat_rate - 5.5) * 4.2
        motor_pts = RANK_BONUS.get(motor_rank, 0.0)
        if b.get("motor_rate2") is not None:
            motor_pts += (float(b["motor_rate2"]) - 35.0) * 0.18
        style_pts = STYLE_BONUS.get(style, 0.0)

        # 展示・前検・ST
        ex_pts = _score_ex_time(ex_time, best_ex)
        zk_pts = _score_zenken(float(zenken_time) if zenken_time is not None else None, best_zenken)
        st_pts, st_tag_avg = _score_avg_st(avg_st, course)
        ex_st_pts, st_tag_ex = _score_ex_st(ex_st_text)

        # 今節成績・体重・チルト
        series_pts = 0.0
        if series_avg is not None:
            series_pts = (3.5 - series_avg) * 2.2
        weight_pts = (53.0 - weight) * 0.25 if weight > 55.0 else 0.0
        tilt_pts = tilt * 2.0 if course >= 3 else -abs(tilt) * 1.5

        # 風向・風速補正
        wind_pts = 0.0
        if wind_speed >= 3.0:
            if wind_dir == "向かい":
                wind_pts = -3.0 if course == 1 else (2.5 if course in (3, 4) else 0.5)
            elif wind_dir == "追い":
                wind_pts = 2.0 if course == 1 else (-1.0 if course in (4, 5, 6) else 0.0)
            elif wind_dir in ("左横", "右横"):
                wind_pts = -1.0 if course == 1 else 0.8

        # バイオ補正（F持ち・出足/回り足バランス）
        bio_pts = 0.0
        if bio_enabled and f_count > 0:
            bio_pts -= 2.5 * f_count

        # F持ち減点トグル
        f_pen_pts = -5.0 * f_count if (f_penalty_enabled and f_count > 0) else 0.0

        total = (
            course_base
            + nat_pts
            + motor_pts
            + style_pts
            + ex_pts
            + zk_pts
            + st_pts
            + ex_st_pts
            + series_pts
            + weight_pts
            + tilt_pts
            + wind_pts
            + bio_pts
            + f_pen_pts
        )

        tags = [t for t in (st_tag_ex, st_tag_avg) if t]
        item = dict(b)
        item["f_count"] = f_count
        item["st_tag"] = "/".join(tags[:1]) if tags else ""
        item["score"] = round(total, 1)
        scored.append(item)

    ranked = sorted(scored, key=lambda x: x["score"], reverse=True)
    ranked = apply_venue_stats_bias(
        ranked,
        venue=venue,
        wind_dir=wind_dir,
        wind_speed=wind_speed,
    )
    return ranked


def judge_race_type(ranked: list[dict], venue: str) -> tuple[str, str]:
    if not ranked:
        return "波乱レース", "データ不足"
    top1 = ranked[0]
    top2 = ranked[1] if len(ranked) > 1 else top1
    gap = top1["score"] - top2["score"]
    base_nige = VENUE_BASE_NIGE.get(venue, 0.54)

    if top1["waku"] == 1 and (gap >= 5.0 or base_nige >= 0.59):
        return "本命レース", f"1号艇軸が優勢（差 {gap:.1f}pt / 場基準 {base_nige*100:.0f}%）"
    return "波乱レース", f"軸が割れ気味または差し・まくり圏（差 {gap:.1f}pt）"


def suggest_scenario(ranked: list[dict], venue: str, wind_dir: str, wind_speed: float) -> str:
    if not ranked:
        return "展開待ち"
    top1 = ranked[0]
    if wind_dir == "向かい" and wind_speed >= 4.0:
        return f"{venue}の向かい風{wind_speed:.0f}m。1号艇の信頼度低下に注意し、3〜4コースの攻め筋を警戒。"
    if top1["waku"] == 1:
        return f"1号艇{top1['player']}の逃げ軸。相手は機力・展示ST上位の差し・まくり差しを厚め。"
    return f"{top1['waku']}号艇{top1['player']}中心の攻め展開。1号艇の残しと外絡みの折衷。"


def suggest_formations(ranked: list[dict], venue: str, bio_enabled: bool = True) -> dict:
    wakus = [int(b["waku"]) for b in ranked]
    if len(wakus) < 4:
        return {"pattern": "基本", "formation_3t": "1-234-23456"}

    w1, w2, w3, w4 = wakus[0], wakus[1], wakus[2], wakus[3]
    top_w = ranked[0]["waku"]

    if top_w == 1:
        s1 = "1"
        s2 = "".join(str(x) for x in sorted({w2, w3, w4}))
        s3 = "".join(str(x) for x in sorted(wakus[:5]))
        pattern = "1頭固定・相手絞り"
    else:
        s1 = "".join(str(x) for x in sorted({w1, w2}))
        s2 = "".join(str(x) for x in sorted({w1, w2, w3}))
        s3 = "".join(str(x) for x in sorted(wakus[:5]))
        pattern = "センター/穴軸・折衷"

    if not bio_enabled:
        pattern += "（バイオOFF）"

    return {
        "pattern": pattern,
        "formation_3t": f"{s1}-{s2}-{s3}",
    }
