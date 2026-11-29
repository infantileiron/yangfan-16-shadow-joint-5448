"""收班后的分层抽检与按抽中概率估算错派率。

抽检总体是已签发交接单中的「放松铆钉」「压紧铆钉」件，按「工位 × 加权票占比
高低」分组。整班名额固定；名额足够每组一件时每组至少 1 件，名额不足时随机
挑选分组，保证每个非空组都有正抽中机会。每件记录其一阶抽中概率 pi，复核结果
回填后按 Horvitz–Thompson 逆概率加权估算工位错派率。未回填的抽样件在其误差
指标上取 0/1 两端，得到估计范围；全部回填后范围收缩为点估计。
"""
import hashlib
from random import Random
from statistics import median

from .measurements import LOOSEN, TIGHTEN

AUDITED_BENCHES = (LOOSEN, TIGHTEN)
HIGH = "票占比高"
LOW = "票占比低"
STRATA = (HIGH, LOW)


def seed_for(run_id, quota):
    return hashlib.sha256(f"{run_id}:{quota}".encode()).hexdigest()


def population(result_rows, approved_samples):
    """取已签发且派往松铆/紧铆工位的件，保留抽检所需的原始判定（仅服务端可见）。"""
    approved = set(approved_samples)
    rows = [
        {
            "sample_id": row["sample_id"], "figure": row["figure"], "bench": row["decision"],
            "confidence_pct": float(row["confidence_pct"]), "prediction": row["prediction"],
        }
        for row in result_rows
        if row["sample_id"] in approved and row["decision"] in AUDITED_BENCHES
    ]
    return sorted(rows, key=lambda row: row["sample_id"])


def _proportional(sizes, n, rng):
    """给每个非空组分配名额：至少 1 件，余额按组大小比例随机分配。"""
    groups = len(sizes)
    allocation = [1] * groups
    for _ in range(n - groups):
        eligible = [index for index in range(groups) if allocation[index] < sizes[index]]
        chosen = rng.choices(
            eligible, weights=[sizes[index] - allocation[index] for index in eligible]
        )[0]
        allocation[chosen] += 1
    return allocation


def _allocate(sizes, n, rng):
    """给每个非空组分配抽检名额，并返回每件的一阶抽中概率。

    n >= 非空组数时每组至少 1 件，余额按组大小比例分配，分组必入样。
    n 不足时随机抽取 n 个组别，每组有 n/组数 的抽中机会；每件 pi 都计入
    这一分组抽中概率，故任一非空组都有正机会。
    """
    groups = len(sizes)
    total = sum(sizes)
    if n >= total:
        return list(sizes), [1.0] * groups

    if n >= groups:
        allocation = _proportional(sizes, n, rng)
        return allocation, [1.0] * groups

    probability = n / groups
    selected = rng.sample(range(groups), n)
    allocation = [1 if index in selected else 0 for index in range(groups)]
    return allocation, [probability] * groups


def build_plan(rows, quota, seed):
    """按种子在整班固定名额内确定样件。

    分组为「工位 × 票占比高低」。名额足够每组一件时每组至少 1 件、余额按组
    大小分配；名额不足时随机挑选分组，保证每个非空组都有正抽中机会。
    中断后同种子重算得到同一批已定样件。
    """
    rng = Random(int(seed, 16))
    plan = {"seed": seed, "quota": quota, "benches": [], "items": []}

    groups = []
    for bench in AUDITED_BENCHES:
        group = sorted((row for row in rows if row["bench"] == bench), key=lambda row: row["sample_id"])
        bench_groups = []
        if group:
            cut = median(row["confidence_pct"] for row in group)
            buckets = {label: [] for label in STRATA}
            for row in group:
                buckets[HIGH if row["confidence_pct"] >= cut else LOW].append(row)
            bench_groups = [
                {"bench": bench, "label": label, "rows": buckets[label]}
                for label in STRATA if buckets[label]
            ]
        groups.extend(bench_groups)
        plan["benches"].append({
            "bench": bench, "population": len(group), "sample_size": 0,
            "strata": [
                {"label": entry["label"], "size": len(entry["rows"]), "allocation": 0}
                for entry in bench_groups
            ],
        })

    if not groups:
        return plan

    total = sum(len(entry["rows"]) for entry in groups)
    sample_size = min(quota, total)
    sizes = [len(entry["rows"]) for entry in groups]
    allocation, probabilities = _allocate(sizes, sample_size, rng)

    by_bench = {item["bench"]: item for item in plan["benches"]}
    for entry, size, count, probability in zip(groups, sizes, allocation, probabilities):
        design = by_bench[entry["bench"]]
        for stratum in design["strata"]:
            if stratum["label"] == entry["label"]:
                stratum["allocation"] = count
                stratum["stratum_probability"] = probability
        design["sample_size"] += count
        if not count:
            continue
        selected = rng.sample(entry["rows"], count)
        pi = probability * count / size
        for row in selected:
            plan["items"].append({
                "sample_id": row["sample_id"], "figure": row["figure"], "bench": entry["bench"],
                "stratum": entry["label"], "pi": pi, "prediction": row["prediction"],
            })

    plan["items"].sort(key=lambda item: item["sample_id"])
    return plan


def blind_order(plan):
    """交卷前的盲检顺序：打乱后不暴露工位与票占比分组。"""
    seed = int(plan["seed"], 16) ^ 0x5BF03635
    items = [{"sample_id": item["sample_id"], "figure": item["figure"]} for item in plan["items"]]
    Random(seed).shuffle(items)
    return items


def blind_sheet(plan, reviewed):
    pending = set(item["sample_id"] for item in plan["items"]) - set(reviewed)
    return {"items": blind_order(plan), "pending": sorted(pending)}


def _weighted(items, verdicts):
    """按每件 pi 累加已知错派权重与未回填权重。

    错派指复核结论不等于已签发的派往工位方向。
    """
    weighted_errors = 0.0
    missing_weight = 0.0
    reviewed = 0
    for item in items:
        if item["sample_id"] in verdicts:
            reviewed += 1
            if verdicts[item["sample_id"]] != item["bench"]:
                weighted_errors += 1.0 / item["pi"]
        else:
            missing_weight += 1.0 / item["pi"]
    return weighted_errors, missing_weight, reviewed


def _bench_estimate(design, items, verdicts, quota):
    population_size = design["population"]
    if not population_size:
        return {
            "bench": design["bench"], "population": 0, "quota": quota, "planned": 0, "sampled": 0,
            "reviewed": 0, "missing": 0, "complete": True,
            "weighted_errors": 0.0, "misassignment_pct": None, "lower_pct": None, "upper_pct": None,
        }

    weighted_errors, missing_weight, reviewed = _weighted(items, verdicts)
    missing = len(items) - reviewed
    # 名额不足时未抽中的分组，其件的一阶概率已含组别抽中机会；本班无样件时
    # 逆概率加权对其贡献计 0，整体估计仍无偏。
    lower = min(1.0, max(0.0, weighted_errors / population_size))
    upper = min(1.0, max(lower, (weighted_errors + missing_weight) / population_size))
    complete = missing == 0
    return {
        "bench": design["bench"], "population": population_size, "quota": quota,
        "planned": design["sample_size"], "sampled": len(items), "reviewed": reviewed,
        "missing": missing, "complete": complete,
        "weighted_errors": round(weighted_errors, 4),
        "misassignment_pct": round(lower * 100, 2) if complete else None,
        "lower_pct": round(lower * 100, 2), "upper_pct": round(upper * 100, 2),
    }


def estimate(plan, verdicts):
    benches = []
    weighted = 0.0
    unknown = 0.0
    sampled = reviewed = 0
    total = 0
    for design in plan["benches"]:
        items = [item for item in plan["items"] if item["bench"] == design["bench"]]
        benches.append(_bench_estimate(design, items, verdicts, plan["quota"]))
        known, missing_weight, seen = _weighted(items, verdicts)
        weighted += known
        unknown += missing_weight
        total += design["population"]
        sampled += len(items)
        reviewed += seen

    if total:
        lower = min(1.0, max(0.0, weighted / total))
        upper = min(1.0, max(lower, (weighted + unknown) / total))
    else:
        lower = upper = None
    complete = bool(total) and sampled == reviewed
    overall = {
        "population": total, "sampled": sampled, "reviewed": reviewed,
        "missing": sampled - reviewed, "complete": complete,
        "lower_pct": round(lower * 100, 2) if lower is not None else None,
        "upper_pct": round(upper * 100, 2) if upper is not None else None,
        "misassignment_pct": round(lower * 100, 2) if complete else None,
    }
    return {
        "benches": benches, "overall": overall,
        "notes": [
            "错派指独立复核结论与已签发派往工位不一致。",
            "各件按实际抽中概率取逆概率权重，逐工位估算总体错派率。",
            "存在未回填的抽样件时给出估计范围：下界按未回填件全部正确、上界按全部错派计；全部回填后收紧为点估计。",
        ],
    }
