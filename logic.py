import re

# バイオ燃料補正は「まくりがやや流れやすい」程度の控えめな係数に調整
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


def parse_flying_count(fl_text: str) -> int:
    """'F1/L0' や 'F2' からフライング回数を返す"""
    if not fl_text:
        return 0
    m = re.search(r"F\s*(\d+)", str(fl_text).upper())
    return int(m.group(1)) if m else 0


def parse_series_avg(series_str: str) -> float | None:
    """'1-1-3-2' のような今節成績文字列から平均着順を返す"""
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


def calc_scores(
    boats: list[dict],
    bio_enabled: bool = True,
    f_penalty_enabled: bool = False,
    feedback_map: dict[str, float] | None = None,
) -> list[dict]:
    best_time = min(b["ex_time"] for b in boats)
    fb = feedback_map or {}
    results = []

    for b in boats:
        m_score = MOTOR_SCORE[b["motor_rank"]]
        t_score = max(0.0, 50.0 - (b["ex_time"] - best_time) * 200.0)

        # 全国勝率ボーナス
        nat_rate = b.get("nat_rate", 5.0) or 5.0
        r_score = max(-10.0, min(15.0, (nat_rate - 5.0) * 5.0))

        # 今節成績ボーナス（平均3.50着基準）
        avg_fin = parse_series_avg(b.get("series_results", ""))
        s_score = (3.5 - avg_fin) * 6.0 if avg_fin is not None else 0.0

        # イン枠の基本優位性（ボートレース本来の1コース有利を素直に加味）
        course_bonus = 10.0 if b["waku"] == 1 else (3.0 if b["waku"] == 2 else 0.0)

        # チルト補正
        tilt = float(b.get("tilt", -0.5) or -0.5)
        tilt_score = max(0.0, tilt + 0.5) * 3.0

        # F持ち減点（任意）
        f_count = parse_flying_count(b.get("fl_text", ""))
        f_pen = (f_count * 4.0) if f_penalty_enabled else 0.0

        # 過去の結果フィードバック補正
        player_key = str(b.get("player", "")).replace(" ", "").replace(" ", "")
        fb_score = float(fb.get(player_key, 0.0))

        bonus = BIO_BONUS[b["style"]] if bio_enabled else 1.0
        base = m_score + t_score + r_score + s_score + course_bonus + tilt_score - f_pen + fb_score
        total = round(base * bonus, 1)

        results.append({
            **b,
            "diff_time": round(b["ex_time"] - best_time, 2),
            "avg_finish": avg_fin,
            "f_count": f_count,
            "fb_score": round(fb_score, 1),
            "score": total,
        })

    results.sort(key=lambda x: x["score"], reverse=True)
    return results


def judge_race_type(ranked: list[dict], diff_threshold: float = 10.0) -> tuple[str, str]:
    """
    イン逃げ本線か、逃げ崩れ（別頭本線）かを素直に判定する。
    """
    if not ranked:
        return "穴レース", "データ不足"

    top = ranked[0]
    second = ranked[1] if len(ranked) > 1 else None
    gap = (top["score"] - second["score"]) if second else 999.0

    b1 = next((b for b in ranked if b["waku"] == 1), None)
    b1_gap = (top["score"] - b1["score"]) if b1 else 999.0

    # 1号艇が1位なら素直に「本命レース（イン逃げ）」
    if top["waku"] == 1:
        return "本命レース", f"1号艇イン逃げ本線（2位との差 +{gap:.1f}pt）"

    # 2〜3位が僅差で1号艇が残れる範囲なら「本命レース（1号艇粘り・差し警戒）」
    if b1 and b1["motor_rank"] != "下位" and b1["f_count"] == 0 and b1_gap <= 5.0:
        return "本命レース", f"1号艇逃げ中心・{top['waku']}号艇の{top['style']}警戒（差 {b1_gap:.1f}pt）"

    # 1号艇が明確に不利なときだけ、そのトップ艇を頭にしたレースとして扱う
    return (
        "穴レース",
        f"イン崩れ注意：{top['waku']}号艇（{top['style']}）が頭候補（2位との差 +{gap:.1f}pt）",
    )


def suggest_scenario(ranked: list[dict]) -> str:
    top = ranked[0]
    waku = top["waku"]
    style = top["style"]
    b1 = next((b for b in ranked if b["waku"] == 1), None)
    b1_gap = (top["score"] - b1["score"]) if b1 else 999.0

    if top["waku"] == 1 or (b1 and b1["motor_rank"] != "下位" and b1["f_count"] == 0 and b1_gap <= 5.0):
        opps = [str(b["waku"]) for b in ranked if b["waku"] != 1][:3]
        return f"1号艇の逃げ本線：相手は {', '.join(opps)} 号艇（道中戦・抜きも警戒）"

    if style == "差し":
        return f"{waku}号艇の差し本線：1号艇が2着に残る形（{waku}-1-全）も押さえ"
    if style == "まくり差し":
        return f"{waku}号艇のまくり差し本線：内残りと展示上位をヒモに"
    if style == "まくり":
        return f"{waku}号艇のまくり展開：外連動や差され（抜き・恵まれ）に注意"

    return f"{waku}号艇中心：機力上位と展示上位へ流す形"


def suggest_formations(ranked: list[dict]) -> dict:
    """
    イン逃げそうなら素直に `1-23-234` 系。
    逃げなさそうなら、その崩し手（トップ艇）を頭にしたフォーメーションを表示。
    """
    top = ranked[0]
    b1 = next((b for b in ranked if b["waku"] == 1), None)
    b1_gap = (top["score"] - b1["score"]) if b1 else 999.0

    # イン逃げ本線
    if top["waku"] == 1 or (b1 and b1["motor_rank"] != "下位" and b1["f_count"] == 0 and b1_gap <= 5.0):
        others = [b["waku"] for b in ranked if b["waku"] != 1]
        second_list = sorted(others[:2])
        third_list = sorted(others[:3])
        formation_3t = f"1 - {''.join(map(str, second_list))} - {''.join(map(str, third_list))}"
        return {
            "pattern": "イン逃げ本線（1号艇頭）",
            "formation_3t": formation_3t,
            "note": "1号艇が逃げ切る前提の王道フォーメーション。点数も絞れて見やすい形。",
        }

    # 逃げなさそうな場合（別頭本線）
    axis = top["waku"]
    others = [b["waku"] for b in ranked if b["waku"] != axis]
    second_list = sorted(others[:2])
    third_list = sorted(others[:4])

    if top["style"] == "差し":
        pattern = f"{axis}号艇 差し本線"
        note = "1号艇が流れたり差されたりする展開想定。2着に1号艇や展示上位を置く形。"
    elif top["style"] == "まくり差し":
        pattern = f"{axis}号艇 まくり差し本線"
        note = "センター・外から突き抜ける展開想定。相手はイン残りと機力上位。"
    elif top["style"] == "まくり":
        pattern = f"{axis}号艇 まくり本線"
        note = "一撃まくりの展開想定。外枠の連動や道中の抜きも視野に入れた形。"
    else:
        pattern = f"{axis}号艇 頭本線"
        note = "イン崩れを想定した頭固定フォーメーション。"

    formation_3t = f"{axis} - {''.join(map(str, second_list))} - {''.join(map(str, third_list))}"
    return {
        "pattern": pattern,
        "formation_3t": formation_3t,
        "note": note,
    }


def update_feedback_from_result(
    ranked: list[dict],
    actual_order: list[int],
    current_feedback: dict[str, float],
    step: float = 2.0,
) -> dict[str, float]:
    """予想順位と実際の着順のズレから、選手ごとの補正スコアを更新する。"""
    pred_rank_map = {b["waku"]: idx + 1 for idx, b in enumerate(ranked)}
    updated = dict(current_feedback)

    for actual_pos, waku in enumerate(actual_order, start=1):
        boat = next((b for b in ranked if b["waku"] == waku), None)
        if not boat:
            continue
        player_key = (
            str(boat.get("player", ""))
            .replace(" ", "")
            .replace(" ", "")
        )
        if not player_key:
            continue
        pred_pos = pred_rank_map.get(waku, actual_pos)
        delta = (pred_pos - actual_pos) * step
        val = updated.get(player_key, 0.0) + delta
        updated[player_key] = round(max(-15.0, min(15.0, val)), 1)

    return updated
