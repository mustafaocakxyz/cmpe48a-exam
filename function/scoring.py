def score_paper(payload: dict) -> dict:
    """Score one handed-in paper. The correct letter travels with the message."""
    by_chapter: dict[str, dict[str, int]] = {}
    wrong = []
    score = 0
    for row in payload["answers"]:
        chapter = by_chapter.setdefault(row["chapter"], {"right": 0, "wrong": 0})
        choice = row.get("choice")
        if choice and choice == row["correct"]:
            score += 1
            chapter["right"] += 1
        else:
            chapter["wrong"] += 1
            wrong.append(
                {
                    "number": row["number"],
                    "choice": choice,
                    "correct": row["correct"],
                }
            )
    return {
        "attempt_id": payload["attempt_id"],
        "score": score,
        "total": len(payload["answers"]),
        "late": bool(payload["late"]),
        "chapters": [
            {"chapter": name, "right": counts["right"], "wrong": counts["wrong"]}
            for name, counts in by_chapter.items()
        ],
        "wrong": wrong,
    }
