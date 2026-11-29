import statistics
from random import Random

import pytest

from src.business.inspection import (
    AUDITED_BENCHES, build_plan, blind_sheet, estimate, population, seed_for,
)
from src.business.measurements import LOOSEN, TIGHTEN


def make_rows(count=60, loosen=12, seed=11):
    rng = Random(seed)
    rows = []
    for index in range(count):
        bench = LOOSEN if index < loosen else TIGHTEN
        rows.append({
            "sample_id": f"S{index:03d}", "figure": "关节", "bench": bench,
            "confidence_pct": rng.uniform(0, 100), "prediction": bench,
        })
    return rows


@pytest.mark.parametrize("quota", [1, 2, 3, 8, 30, 61])
def test_plan_is_reproducible_for_same_seed(quota):
    rows = make_rows()
    seed = seed_for("run-fixed", quota)
    first = build_plan(rows, quota, seed)
    second = build_plan(list(reversed(rows)), quota, seed)
    assert first == second


def test_plan_only_uses_approved_audited_samples():
    result_rows = [
        {"sample_id": "A", "figure": "甲", "decision": LOOSEN, "confidence_pct": 80.0, "prediction": LOOSEN},
        {"sample_id": "B", "figure": "乙", "decision": TIGHTEN, "confidence_pct": 40.0, "prediction": TIGHTEN},
        {"sample_id": "C", "figure": "丙", "decision": TIGHTEN, "confidence_pct": 90.0, "prediction": TIGHTEN},
        {"sample_id": "D", "figure": "丁", "decision": "保持现状", "confidence_pct": 70.0, "prediction": "保持现状"},
        {"sample_id": "E", "figure": "戊", "decision": "台架复测", "confidence_pct": 60.0, "prediction": LOOSEN},
    ]
    rows = population(result_rows, ["A", "B", "D", "E"])
    assert [row["sample_id"] for row in rows] == ["A", "B"]


def test_small_quota_gives_every_nonempty_group_positive_chance():
    """名额不足每组一件时，随机挑选组别，每个非空组都有抽中机会。"""
    rows = []
    for index in range(8):
        rows.append({
            "sample_id": f"T{index}", "figure": "关节", "bench": TIGHTEN,
            "confidence_pct": 90.0 if index % 2 == 0 else 50.0, "prediction": TIGHTEN,
        })
    strata = set()
    for k in range(200):
        plan = build_plan(rows, 1, f"{k:064x}")
        items = [item for item in plan["items"] if item["bench"] == TIGHTEN]
        strata.update(item["stratum"] for item in items)
    assert strata == {"票占比高", "票占比低"}
    # 未中签分组的组别概率仍计入其成员 pi
    plan = build_plan(rows, 1, "00" * 32)
    for item in plan["items"]:
        assert 0 < item["pi"] <= 1


def test_small_quota_estimator_is_unbiased_over_seeds():
    rows = make_rows(count=200, loosen=40)
    rng = Random(7)
    truth = {
        row["sample_id"]: ("保持现状" if rng.random() < 0.35 else row["prediction"])
        for row in rows
    }
    true_rate = sum(truth[row["sample_id"]] != row["prediction"] for row in rows) / len(rows)
    # 名额 2 少于 4 个分组：随机挑选分组，逆概率加权仍应跨种子无偏。
    estimates = []
    for k in range(400):
        plan = build_plan(rows, 2, f"{k:064x}")
        estimates.append(estimate(plan, {item["sample_id"]: truth[item["sample_id"]] for item in plan["items"]})
                         ["overall"]["misassignment_pct"])
    assert abs(statistics.mean(estimates) - true_rate * 100) < 5


def test_ranges_tighten_as_findings_arrive_and_late_records_revise():
    rows = make_rows(count=60, loosen=12)
    plan = build_plan(rows, 6, seed_for("run", 6))
    items = plan["items"]
    truth = {item["sample_id"]: item["prediction"] for item in items}

    empty = estimate(plan, {})
    for bench in empty["benches"]:
        assert bench["complete"] is False
        assert bench["misassignment_pct"] is None
        assert bench["lower_pct"] <= bench["upper_pct"]

    partial = {items[0]["sample_id"]: ("保持现状" if items[0]["prediction"] != "保持现状" else LOOSEN)}
    half = estimate(plan, partial)
    assert half["overall"]["upper_pct"] >= half["overall"]["lower_pct"]
    assert half["overall"]["complete"] is False

    full = estimate(plan, truth)
    assert full["overall"]["complete"] is True
    assert full["overall"]["lower_pct"] == full["overall"]["upper_pct"] == full["overall"]["misassignment_pct"]

    revised = {**truth, items[0]["sample_id"]: "保持现状" if items[0]["prediction"] != "保持现状" else LOOSEN}
    corrected = estimate(plan, revised)
    assert corrected["overall"]["misassignment_pct"] > 0


def test_blind_sheet_does_not_leak_bench_or_stratum():
    rows = make_rows()
    plan = build_plan(rows, 6, seed_for("run", 6))
    sheet = blind_sheet(plan, set())
    serialized = repr(sheet)
    for word in AUDITED_BENCHES + ("票占比高", "票占比低", "prediction", "pi", "stratum"):
        assert word not in serialized
    assert {item["sample_id"] for item in sheet["items"]} == {
        item["sample_id"] for item in plan["items"]
    }


def test_findings_only_tighten_never_widen():
    rows = make_rows(count=80, loosen=20)
    plan = build_plan(rows, 4, seed_for("run", 4))
    items = plan["items"]
    truth = {item["sample_id"]: item["prediction"] for item in items}
    previous_width = None
    for count in range(len(items) + 1):
        verdicts = {item["sample_id"]: truth[item["sample_id"]] for item in items[:count]}
        result = estimate(plan, verdicts)
        width = (result["overall"]["upper_pct"] or 0) - (result["overall"]["lower_pct"] or 0)
        if previous_width is not None:
            assert width <= previous_width + 1e-9
        previous_width = width

