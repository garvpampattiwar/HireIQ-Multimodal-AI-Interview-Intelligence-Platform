from typing import Any


def compute_normalized_score(
    criterion_scores: list[dict[str, Any]],
    rubric_criteria: list[dict[str, Any]],
) -> float:
    """
    Deterministic weighted normalization from 0..5 criterion scores to 0..100.
    Strictly uses rubric criteria weights and answer-content scores only.
    """
    weight_map = {c["key"]: float(c["weight"]) for c in rubric_criteria}
    total_weight = sum(weight_map.values())
    if total_weight <= 0:
        raise ValueError("Rubric weights sum to zero")

    weighted = 0.0
    for item in criterion_scores:
        key = item["criterion_key"]
        if key in weight_map:
            weighted += (float(item["score"]) / 5.0) * (weight_map[key] / total_weight)
    return round(max(0.0, min(100.0, weighted * 100.0)), 2)


def compute_session_summary(
    response_evaluations: list[dict[str, Any]],
    proceed_threshold: float = 75.0,
    hold_threshold: float = 50.0,
) -> tuple[float | None, dict[str, float], str]:
    """
    Aggregate per-question evaluations into overall_score, dimension_scores,
    and deterministic Proceed / Hold / Reject / Manual Review recommendation.

    FAIRNESS INVARIANT: Sentiment and confidence signals are NEVER passed here.
    """
    if not response_evaluations:
        return None, {}, "manual_review"

    has_manual_review = any(
        ev.get("validation_status") != "valid" or ev.get("normalized_score") is None
        for ev in response_evaluations
    )

    valid_scores = [
        float(ev["normalized_score"])
        for ev in response_evaluations
        if ev.get("validation_status") == "valid" and ev.get("normalized_score") is not None
    ]

    dim_totals: dict[str, list[float]] = {}
    for ev in response_evaluations:
        if ev.get("validation_status") != "valid":
            continue
        for c in ev.get("criterion_scores", []):
            name = c.get("criterion_name") or c.get("criterion_key", "criterion")
            dim_totals.setdefault(name, []).append((float(c["score"]) / 5.0) * 100.0)

    dimension_scores = {
        k: round(sum(vals) / len(vals), 1) for k, vals in dim_totals.items() if vals
    }

    if has_manual_review or not valid_scores:
        partial_avg = round(sum(valid_scores) / len(valid_scores), 2) if valid_scores else None
        return partial_avg, dimension_scores, "manual_review"

    overall = round(sum(valid_scores) / len(valid_scores), 2)
    if overall >= proceed_threshold:
        recommendation = "proceed"
    elif overall >= hold_threshold:
        recommendation = "hold"
    else:
        recommendation = "reject"
    return overall, dimension_scores, recommendation
