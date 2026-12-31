from __future__ import annotations

from datetime import datetime, timedelta, timezone

VENUE_STATS_2026 = {
    # 九州地方
    "大村": {
        "region": "九州",
        "water": "海水",
        "tide": True,
        "c1_win_q4": 67.3,
        "c1_nige_q4": 97.0,
        "keep_c1_q4": 99.8,
        "season_c1": {"spring": 59.0, "summer": 57.5, "autumn": 65.3, "winter": 65.8},
    },
    "唐津": {
        "region": "九州",
        "water": "淡水",
        "tide": False,
        "c1_win_q4": 60.6,
        "c1_nige_q4": 97.1,
        "keep_c1_q4": 98.7,
        "season_c1": {"spring": 57.9, "summer": 57.8, "autumn": 60.4, "winter": 57.3},
    },
    "福岡": {
        "region": "九州",
        "water": "汽水",
        "tide": True,
        "c1_win_q4": 56.7,
        "c1_nige_q4": 94.1,
        "keep_c1_q4": 99.2,
        "season_c1": {"spring": 62.0, "summer": 60.2, "autumn": 59.7, "winter": 58.1},
    },
    "芦屋": {
        "region": "九州",
        "water": "淡水",
        "tide": False,
        "c1_win_q4": 65.3,
        "c1_nige_q4": 95.3,
        "keep_c1_q4": 99.8,
        "season_c1": {"spring": 61.8, "summer": 58.0, "autumn": 64.6, "winter": 63.7},
    },
    "若松": {
        "region": "九州",
        "water": "海水",
        "tide": True,
        "c1_win_q4": 58.4,
        "c1_nige_q4": 94.7,
        "keep_c1_q4": 100.0,
        "season_c1": {"spring": 59.3, "summer": 56.9, "autumn": 57.6, "winter": 64.0},
    },
    # 中国地方
    "下関": {
        "region": "中国",
        "water": "海水",
        "tide": True,
        "c1_win_q4": 62.3,
        "c1_nige_q4": 96.0,
        "keep_c1_q4": 98.3,
        "season_c1": {"spring": 64.5, "summer": 62.2, "autumn": 63.9, "winter": 60.1},
    },
    "徳山": {
        "region": "中国",
        "water": "海水",
        "tide": True,
        "c1_win_q4": 56.6,
        "c1_nige_q4": 95.3,
        "keep_c1_q4": 99.8,
        "season_c1": {"spring": 65.0, "summer": 57.8, "autumn": 59.5, "winter": 62.0},
    },
    "宮島": {
        "region": "中国",
        "water": "海水",
        "tide": True,
        "c1_win_q4": 62.5,
        "c1_nige_q4": 95.4,
        "keep_c1_q4": 99.1,
        "season_c1": {"spring": 58.1, "summer": 57.7, "autumn": 60.2, "winter": 57.9},
    },
    "児島": {
        "region": "中国",
        "water": "海水",
        "tide": True,
        "c1_win_q4": 51.1,
        "c1_nige_q4": 95.2,
        "keep_c1_q4": 99.2,
        "season_c1": {"spring": 57.8, "summer": 54.7, "autumn": 49.1, "winter": 54.7},
    },
    # 四国地方
    "丸亀": {
        "region": "四国",
        "water": "海水",
        "tide": True,
        "c1_win_q4": 56.1,
        "c1_nige_q4": 98.1,
        "keep_c1_q4": 98.6,
        "season_c1": {"spring": 59.1, "summer": 55.9, "autumn": 55.3, "winter": 53.6},
    },
    "鳴門": {
        "region": "四国",
        "water": "海水",
        "tide": True,
        "c1_win_q4": 50.7,
        "c1_nige_q4": 94.1,
        "keep_c1_q4": 99.8,
        "season_c1": {"spring": 47.2, "summer": 55.3, "autumn": 49.1, "winter": 48.6},
    },
}


def get_season_key(month: int | None = None) -> str:
    if month is None:
        jst = timezone(timedelta(hours=9))
        month = datetime.now(jst).month
    if month in (3, 4, 5):
        return "spring"
    if month in (6, 7, 8):
        return "summer"
    if month in (9, 10, 11):
        return "autumn"
    return "winter"


def apply_venue_stats_bias(
    boats: list[dict],
    venue: str,
    wind_dir: str = "なし",
    wind_speed: float = 0.0,
    weight: float = 0.12,
    month: int | None = None,
) -> list[dict]:
    """未登録の場（残り13場）はそのまま返し、登録済みの11場だけ季節・干満・風向で軽く補正する。"""
    stat = VENUE_STATS_2026.get(venue)
    if not stat:
        return boats

    season = get_season_key(month)
    c1_season = stat["season_c1"].get(season, stat["c1_win_q4"])
    c1_ref = (stat["c1_win_q4"] * 0.5) + (c1_season * 0.5)
    c1_diff = (c1_ref - 60.0) * weight

    strong_headwind = wind_dir == "向かい" and wind_speed >= 4.0

    for b in boats:
        course = int(b.get("course", b.get("waku", 1)))
        bonus = 0.0

        if course == 1:
            bonus += c1_diff
            if stat["tide"] and strong_headwind:
                bonus -= 1.5
        elif course in (3, 4) and stat["tide"] and strong_headwind:
            bonus += 1.0

        b["score"] = round(float(b.get("score", 0.0)) + bonus, 2)

    return sorted(boats, key=lambda x: x.get("score", 0.0), reverse=True)
