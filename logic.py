BIO_BONUS = {
    "逃げ": 1.00,
    "差し": 1.15,
    "まくり差し": 1.20,
    "まくり": 0.90,
}

MOTOR_SCORE = {
    "上位": 50,
    "中堅": 30,
    "下位": 10,
}


def parse_series_avg(series_str: str) -> float | None:
    """'1-1-3-2' のような今節成績文字列から平均着順を返す"""
    if not series_str:
        return None
    nums = []
    for ch in str(series_str).replace(" ", "").replace("-", "").replace("/", ""):
        if ch in "123456":
            nums.append(int(ch))
    if not nums:
        return None
    return round(sum(nums) / len(nums), 2)


def calc_scores(boats: list[dict], bio_enabled: bool = True) -> list[dict]:
    best_time = min(b["ex_time"] for b in boats)
    results = []

    for b in boats:
        m_score = MOTOR_SCORE[b["motor_rank"]]
        t_score = max(0.0, 50.0 - (b["ex_time"] - best_time) * 200.0)

        # 全国勝率ボーナス（基準5.00から上下に最大±10pt程度）
        nat_rate = b.get("nat_rate", 5.0) or 5.0
        r_score = max(-10.0, min(15.0, (nat_rate - 5.0) * 5.0))

        # 今節成績ボーナス（平均着順3.50基準。1着平均なら+15pt、6着平均なら-15pt）
        avg_fin = parse_series_avg(b.get("series_results", ""))
        s_score = (3.5 - avg_fin) * 6.0 if avg_fin is not None else 0.0

        bonus = BIO_BONUS[b["style"]] if bio_enabled else 1.0
        total = round((m_score + t_score + r_score + s_score) * bonus, 1)

        results.append({
            **b,
            "diff_time": round(b["ex_time"] - best_time, 2),
            "avg_finish": avg_fin,
            "score": total,
        })

    results.sort(key=lambda x: x["score"], reverse=True)
    return results


def judge_race_type(ranked: list[dict], diff_threshold: float = 10.0) -> tuple[str, str]:
    """1号艇逃げの優位性から、本命レース／穴レースを判定する"""
    if not ranked:
        return "穴レース", "データ不足"

    top = ranked[0]
    second = ranked[1] if len(ranked) > 1 else None
    gap = (top["score"] - second["score"]) if second else 999.0

    if top["waku"] == 1 and top["style"] == "逃げ" and gap >= diff_threshold:
        return "本命レース", f"1号艇逃げ優勢（2位との差 +{gap:.1f}pt）"

    return (
        "穴レース",
        f"{top['waku']}号艇（{top['style']}）が軸候補（2位との差 +{gap:.1f}pt）",
    )


def suggest_scenario(ranked: list[dict]) -> str:
    top = ranked[0]
    waku = top["waku"]
    style = top["style"]

    second_waku = ranked[1]["waku"] if len(ranked) > 1 else None
    third_waku = ranked[2]["waku"] if len(ranked) > 2 else None

    if style == "まくり差し":
        if second_waku is not None and third_waku is not None:
            return (
                f"{waku}コースまくり差し警戒："
                f"{waku}-{second_waku}-全 / {waku}-{third_waku}-{second_waku} 軸目線"
            )
        return f"{waku}コースまくり差し警戒：軸は{waku}号艇、相手は機力・展示上位"

    if style == "差し":
        return f"{waku}号艇の差し本線：相手は展示上位とモーター上位"

    if style == "まくり":
        return f"{waku}号艇のまくり注意（バイオ補正で過信禁物）"

    return f"{waku}号艇中心：モーター上位・展示差を重視してヒモ選び"


def suggest_formations(ranked: list[dict]) -> dict:
    """順位・決まり手・モーターランクから、3連単フォーメーション案を作る"""
    top = ranked[0]
    second = ranked[1]
    third = ranked[2]
    fourth = ranked[3]

    axis = top["waku"]
    opponents_2nd = sorted({second["waku"], third["waku"]})
    opponents_3rd = sorted({
        b["waku"] for b in ranked[:4]
        if b["waku"] != axis
    })

    if top["style"] in ("差し", "まくり差し"):
        pattern = "差し・まくり差し軸（バイオ補正型）"
        formation_3t = (
            f"{axis} - {'/'.join(map(str, opponents_2nd))} - "
            f"{'/'.join(map(str, opponents_3rd))}"
        )
        note = "1着固定にしつつ、2〜3着は機力上位と展示差が小さい艇を広めに拾う形"
    elif top["style"] == "まくり":
        pattern = "まくり主導（叩き合い警戒）"
        formation_3t = f"{axis} - {second['waku']}/{fourth['waku']} - 全"
        note = "バイオ環境では突き抜け切れないケースもあるため、2着折り返しやヒモ穴を意識"
    else:
        pattern = "逃げベース（相手絞り）"
        formation_3t = (
            f"{axis} - {second['waku']}/{third['waku']} - "
            f"{second['waku']}/{third['waku']}/{fourth['waku']}"
        )
        note = "機力下位を切って、上位・中堅＋展示上位に絞る形"

    return {
        "pattern": pattern,
        "formation_3t": formation_3t,
        "note": note,
    }
