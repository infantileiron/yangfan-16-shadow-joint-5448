from random import Random

from .measurements import DIRECTIONS

FIGURES = ("灯市书生右肘", "荷塘船娘左肩", "山路驴客右膝", "巡夜鼓手左腕")


def joint(sample, split, figure, torque, lever, play, swing, target=None):
    return {
        "sample_id": sample, "split": split, "figure": figure,
        "force_cn": round(100 * torque / lever, 4), "lever_mm": lever,
        "play_mm": round(play, 3), "return_deg": round(swing, 2), "target": target,
    }


def demo_rows():
    rng = Random(1619)
    rows = []
    for index in range(180):
        label = index % 3
        torque = rng.uniform(*((21, 39), (6, 19), (12, 25))[label])
        play = rng.uniform(*((0.08, 0.32), (0.30, 1.05), (0.18, 0.45))[label])
        swing = rng.uniform(*((5, 22), (24, 52), (17, 36))[label])
        rows.append(joint(f"JY-H{index + 1:03}", "训练" if index < 144 else "留出",
                          FIGURES[index % 4], torque, rng.choice((25, 35, 45)), play, swing, DIRECTIONS[label]))
    pending = [
        (34, 32, .15, 10), (10, 29, .83, 43), (19, 36, .25, 27), (48, 42, .26, 19),
        (24, 38, .37, 24), (15, 37, .44, 33), (27, 25, .28, 20), (8, 35, .49, 39),
    ]
    rows.extend(joint(f"JY-P{index:02}", "待调", FIGURES[(index - 1) % 4], *values)
                for index, values in enumerate(pending, start=1))
    return rows
