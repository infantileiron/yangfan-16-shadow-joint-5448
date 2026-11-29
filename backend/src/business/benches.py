import numpy as np

from .measurements import DIRECTIONS, RETEST, measurements


def assign_benches(candidates, classifier, minimum_vote):
    values = measurements(candidates)
    winners, votes = classifier.predict(values)
    results = []
    for row, measurement, winner, shares in zip(candidates, values, winners, votes):
        confidence = float(shares.max())
        tied = np.count_nonzero(np.isclose(shares, confidence, rtol=0, atol=1e-9)) > 1
        limits = classifier.range_flags(measurement)
        if limits:
            decision, reason = RETEST, "超历史量程：" + "、".join(limits)
        elif tied:
            decision, reason = RETEST, "最高加权票并列。"
        elif confidence < minimum_vote:
            decision, reason = RETEST, "加权票占比低于直派门槛。"
        else:
            decision, reason = str(winner), "最高加权票达到直派门槛。"
        results.append({
            "sample_id": row["sample_id"], "figure": row["figure"],
            "torque_n_mm": round(float(measurement[0]), 3), "prediction": str(winner),
            "confidence_pct": round(confidence * 100, 2), "decision": decision, "reason": reason,
        })
    return sorted(results, key=lambda row: (row["decision"] != RETEST, row["confidence_pct"], row["sample_id"]))


def bench_sheet(result):
    queues = [
        {
            "operation": lane,
            "items": [
                {"sample_id": row["sample_id"], "figure": row["figure"], "reason": row["reason"]}
                for row in result["rows"] if row["decision"] == lane
            ],
        }
        for lane in (RETEST, *DIRECTIONS)
    ]
    return {"queues": queues, "holdout_confusion": result["confusion"]}
