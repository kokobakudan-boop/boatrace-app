import re

BIO_BONUS = {
    "逃げ": 1.00,
    "差し": 1.02,
    "まくり差し": 1.03,
    "まくり": 0.95,
}

MOTOR_SCORE = {
    "上位": 50,
    "中堅": 30,
    "下位": 10,
}

VENUE_IN_BONUS = {
    "大村": 10.0,
    "徳山": 8.0,
    "芦屋": 5.0,
    "下関": 5.0,
    "戸田": -7.0,
    "江戸川": -7.0,
    "平和島": -5.0,
}


def parse_flying_count(fl_text: str) -> int:
    if not fl_text:
        return 0
    m = re.search(r"F\s*(\d+)", str(fl_text).upper())
    return int(m.group(1)) if m else 0


def parse_series_avg(series_str: str) -> float | None:
    if not series_str:
        return None
    nums = [
        int(ch)
        for ch in str(series_str).replace(" ", "").replace("-", "").replace("/", "")
        if ch in "123456"
    ]
    if not nums:
        return None
    return round(sum(nums) / len(nums), 2)


def parse_ex_st_value(st_text: str) -> tuple[bool, float | None]:
    if not st_text:
        return False, None
    s = str(st_text).strip().upper().replace(" ", "")
    is_f = s.startswith("F")
    s_num = s.lstrip("FL")
    m = re.search(r"(\d?\.\d+)", s_num)
    if not m:
        return is_f, None
    val = float(m.group(1))
    if val >= 1.0:
        val = val / 100.0
    return is_f, val


def calc_wind_bonus(waku: int, wind_dir: str, wind_speed: float) -> float:
    if wind_dir == "なし" or wind_speed <= 0:
        return 0.0

    strong = wind_speed >= 3.0
    very_strong = wind_speed >= 5.0

    if wind_dir == "向かい":
        if not strong:
            return 2.0 if waku == 1 else 0.0
        if waku == 1:
            return -6.0 if very_strong else -3.0
        if waku in (3, 4, 5, 6):
            return 5.0 if very_strong else 3.0
        return 0.0

    if wind_dir == "追い":
        if wind_speed <= 2.0:
            return 2.0 if waku in (1, 2) else 0.0
        if wind_speed <= 4.0:
            return 3.0 if waku in (2, 3, 4) else -2.0
        return 4.0 if waku in (2, 3, 4, 5, 6) else -5.0

    if wind_dir == "左横":
        if wind_speed <= 2.0:
            return 2.0 if waku == 1 else 0.0
        return 3.0 if waku in (3, 4) else -1.0

    if wind_dir == "右横":
        if wind_speed <= 1.0:
            return 1.0 if waku == 1 else 0.0
        return 3.5 if waku in (2, 3, 4, 5, 6) else -4.0

    return 0.0


def calc_st_bonus(st_text: str) -> tuple[float, str]:
    is_f, val = parse_ex_st_value(st_text)
    if val is None:
        return 0.0, ""
    if is_f and val >= 0.05:
        return -8.0, f"展示F.{int(round(val*100)):02d}(攻め過多)"
    if is_f:
        return -3.0, f"展示F.{int(round(val*100)):02d}"
    if val >= 0.15:
        return -5.0, f"展示.{int(round(val*100)):02d}(遅れ)"
    if val <= 0.08:
        return 3.0, f"展示.{int(round(val*100)):02d}(好発)"
    return 0.0, ""


def calc_zenken_and_rate_bonus(b: dict, best_zenken: float | None) -> float:
    """モーター2連率・ボート2連率・前検タイムの補正値を算出"""
    bonus = 0.0

    m_rate = b.get("motor_rate2")
    if m_rate is not None:
        try:
            mr = float(m_rate)
            # 35%を基準に、45%で+6pt、54%で+11.4pt、28%で-4.2pt
            bonus += max(-8.0, min(14.0, (mr - 35.0) * 0.6))
        except (TypeError, ValueError):
            pass

    b_rate = b.get("boat_rate2")
    if b_rate is not None:
        try:
            br = float(b_rate)
            # 35%基準で ±3pt 程度
            bonus += max(-3.0, min(4.0, (br - 35.0) * 0.25))
        except (TypeError, ValueError):
            pass

    z_time = b.get("zenken_time")
    if z_time is not None and best_zenken is not None:
        try:
            zt = float(z_time)
            diff = max(0.0, zt - best_zenken)
            # 前検トップなら+6pt、0.05差で+3.5pt、0.12以上差で0pt
            bonus += max(0.0, 6.0 - diff * 50.0)
        except (TypeError, ValueError):
            pass

    return round(bonus, 2)


def calc_scores(
    boats: list[dict],
    venue: str = "住之江",
    wind_dir: str = "なし",
    wind_speed: float = 0.0,
    bio_enabled: bool = True,
    f_penalty_enabled: bool = False,
    best_zenken: float | None = None,
) -> list[dict]:
    best_time = min(b["ex_time"] for b in boats)
    if best_zenken is None:
        z_vals = [float(b["zenken_time"]) for b in boats if b.get("zenken_time") is not None]
        best_zenken = min(z_vals) if z_vals else None

    venue_in = VENUE_IN_BONUS.get(venue, 0.0)
    results = []

    for b in boats:
        m_score = MOTOR_SCORE[b["motor_rank"]]
        t_score = max(0.0, 50.0 - (b["ex_time"] - best_time) * 200.0)

        nat_rate = b.get("nat_rate", 5.0) or 5.0
        r_score = max(-10.0, min(15.0, (nat_rate - 5.0) * 5.0))

        avg_fin = parse_series_avg(b.get("series_results", ""))
        s_score = (3.5 - avg_fin) * 6.0 if avg_fin is not None else 0.0

        course_bonus = 10.0 if b["waku"] == 1 else (3.0 if b["waku"] == 2 else 0.0)
        if b["waku"] == 1:
            course_bonus += venue_in
        elif venue == "大村" and b["waku"] in (2, 3):
            course_bonus += 4.0

        tilt = float(b.get("tilt", -0.5) or -0.5)
        tilt_score = max(0.0, tilt + 0.5) * 3.0

        f_count = parse_flying_count(b.get("fl_text", ""))
        f_pen = (f_count * 4.0) if f_penalty_enabled else 0.0

        wind_bonus = calc_wind_bonus(b["waku"], wind_dir, wind_speed)
        st_bonus, st_tag = calc_st_bonus(b.get("ex_st", ""))
        zk_bonus = calc_zenken_and_rate_bonus(b, best_zenken)

        bonus = BIO_BONUS[b["style"]] if bio_enabled else 1.0
        base = (
            m_score
            + t_score
            + r_score
            + s_score
            + course_bonus
            + tilt_score
            + wind_bonus
            + st_bonus
            + zk_bonus
            - f_pen
        )
        total = round(base * bonus, 1)

        results.append({
            **b,
            "diff_time": round(b["ex_time"] - best_time, 2),
            "avg_finish": avg_fin,
            "f_count": f_count,
            "st_tag": st_tag,
            "zk_bonus": zk_bonus,
            "score": total,
        })

    results.sort(key=lambda x: x["score"], reverse=True)
    return results


def judge_race_type(ranked: list[dict], venue: str = "住之江") -> tuple[str, str]:
    if not ranked:
        return "穴レース", "データ不足"

    top = ranked[0]
    second = ranked[1] if len(ranked) > 1 else None
    gap = (top["score"] - second["score"]) if second else 999.0

    b1 = next((b for b in ranked if b["waku"] == 1), None)
    b1_gap = (top["score"] - b1["score"]) if b1 else 999.0

    if top["waku"] == 1:
        return "本命レース", f"{venue}・1号艇イン逃げ本線（2位差 +{gap:.1f}pt）"

    if b1 and b1["motor_rank"] != "下位" and b1["f_count"] == 0 and b1_gap <= 5.0:
        return "本命レース", f"{venue}・1号艇逃げ中心（{top['waku']}号艇警戒）"

    return (
        "穴レース",
        f"{venue}・イン崩れ警戒：{top['waku']}号艇（{top['style']}）が頭候補",
    )


def suggest_scenario(ranked: list[dict], venue: str = "住之江", wind_dir: str = "なし", wind_speed: float = 0.0) -> str:
    top = ranked[0]
    waku = top["waku"]
    b1 = next((b for b in ranked if b["waku"] == 1), None)
    b1_gap = (top["score"] - b1["score"]) if b1 else 999.0

    wind_note = f"（{wind_dir}風 {wind_speed:.0f}m）" if wind_dir != "なし" and wind_speed > 0 else ""
    if top["waku"] == 1 or (b1 and b1["motor_rank"] != "下位" and b1["f_count"] == 0 and b1_gap <= 5.0):
        opps = [str(b["w"]) if "w" in b else str(b["waku"]) for b in ranked if b["waku"] != 1][:3]
        return f"1号艇の逃げ本線{wind_note}：相手は {', '.join(opps)} 号艇"
    return f"{waku}号艇の{top['style']}本線{wind_note}：イン崩れ・道中戦に注意"


def suggest_formations(ranked: list[dict], venue: str = "住之江", bio_enabled: bool = True) -> dict:
    top = ranked[0]
    b1 = next((b for b in ranked if b["waku"] == 1), None)
    b1_gap = (top["score"] - b1["score"]) if b1 else 999.0

    if top["waku"] == 1 or (b1 and b1["motor_rank"] != "下位" and b1["f_count"] == 0 and b1_gap <= 5.0):
        others = [b["waku"] for b in ranked if b["waku"] != 1]
        second_list = sorted(others[:2])
        third_list = sorted(others[:3])
        formation_3t = f"1 - {''.join(map(str, second_list))} - {''.join(map(str, third_list))}"
        extra = " / 穴押さえ: 23-1234, 23-234-1" if (venue == "大村" and bio_enabled) else ""
        return {
            "pattern": "イン逃げ本線（1号艇頭）",
            "formation_3t": formation_3t,
            "note": f"1号艇逃げ切り前提の王道フォーメーション{extra}。",
        }

    axis = top["waku"]
    others = [b["waku"] for b in ranked if b["waku"] != axis]
    second_list = sorted(others[:2])
    third_list = sorted(others[:4])
    formation_3t = f"{axis} - {''.join(map(str, second_list))} - {''.join(map(str, third_list))}"
    return {
        "pattern": f"{axis}号艇 {top['style']}本線",
        "formation_3t": formation_3t,
        "note": "イン崩れを想定した別頭フォーメーション。",
    }
