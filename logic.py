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

def calc_scores(boats: list[dict], bio_enabled: bool = True) -> list[dict]:
    best_time = min(b["ex_time"] for b in boats)
    results = []

    for b in boats:
        m_score = MOTOR_SCORE[b["motor_rank"]]
        t_score = max(0.0, 50.0 - (b["ex_time"] - best_time) * 200.0)
        bonus = BIO_BONUS[b["style"]] if bio_enabled else 1.0
        total = round((m_score + t_score) * bonus, 1)

        results.append({
            **b,
            "diff_time": round(b["ex_time"] - best_time, 2),
            "score": total,
        })

    results.sort(key=lambda x: x["score"], reverse=True)
    return results

def suggest_scenario(ranked: list[dict]) -> str:
    top = ranked[0]
    if top["waku"] == 3 and top["style"] == "まくり差し":
        return "3コースまくり差し警戒：3-1-全 / 3-2-1 軸目線"
    if top["style"] == "差し":
        return f"{top['waku']}号艇の差し本線：相手は展示上位とモーター上位"
    if top["style"] == "まくり":
        return f"{top['waku']}号艇のまくり注意（バイオ補正で過信禁物）"
    return f"{top['waku']}号艇中心：モーター上位・展示差を重視してヒモ選び"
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

    # バイオ燃料環境：差し・まくり差しが軸ならヒモに内枠・モーター上位を厚め
    if top["style"] in ("差し", "まくり差し"):
        pattern = "差し・まくり差し軸（バイオ補正型）"
        formation_3t = f"{axis} - {'/'.join(map(str, opponents_2nd))} - {'/'.join(map(str, opponents_3rd))}"
        note = "1着固定にしつつ、2〜3着は機力上位と展示差が小さい艇を広めに拾う形"
    elif top["style"] == "まくり":
        pattern = "まくり主導（叩き合い警戒）"
        formation_3t = f"{axis} - {second['waku']}/{fourth['waku']} - 全"
        note = "バイオ環境では突き抜け切れないケースもあるため、2着折り返しやヒモ穴を意識"
    else:
        pattern = "逃げベース（相手絞り）"
        formation_3t = f"{axis} - {second['waku']}/{third['waku']} - {second['waku']}/{third['waku']}/{fourth['waku']}"
        note = "機力下位を切って、上位・中堅＋展示上位に絞る形"

    return {
        "pattern": pattern,
        "formation_3t": formation_3t,
        "note": note,
    }
