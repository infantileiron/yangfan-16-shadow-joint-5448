import numpy as np

LOOSEN = "放松铆钉"
TIGHTEN = "压紧铆钉"
KEEP = "保持现状"
RETEST = "台架复测"
DIRECTIONS = (LOOSEN, TIGHTEN, KEEP)
FEATURE_NAMES = ("启动扭矩", "侧隙", "回摆角")


def measurements(rows):
    return np.asarray([
        [row["force_cn"] * row["lever_mm"] / 100, row["play_mm"], row["return_deg"]]
        for row in rows
    ], dtype=float)


def split_measurements(rows):
    training, holdout, candidates = (
        [row for row in rows if row["split"] == split] for split in ("训练", "留出", "待调")
    )
    if len(training) < 36 or len(holdout) < 12 or not candidates:
        raise ValueError("至少需要 36 条训练、12 条独立留出和 1 条待调记录。")
    for group, name, min_class in ((training, "训练", 8), (holdout, "留出", 3)):
        labels = [row["target"] for row in group]
        if any(label not in DIRECTIONS for label in labels):
            raise ValueError(f"{name}记录必须填写师傅的返调结论。")
        if any(labels.count(label) < min_class for label in DIRECTIONS):
            raise ValueError(f"{name}组每种返调结论至少需要 {min_class} 条。")
    if any(row["target"] is not None for row in candidates):
        raise ValueError("待调关节应保留空白的师傅结论。")
    return training, holdout, candidates
