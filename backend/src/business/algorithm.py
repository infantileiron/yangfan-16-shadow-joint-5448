from .benches import assign_benches
from .booster import JointClassifier
from .measurements import RETEST, split_measurements


def analyze(rows, parameter):
    training, holdout, candidates = split_measurements(rows)
    classifier = JointClassifier(training)
    output = assign_benches(candidates, classifier, parameter)
    retest = sum(row["decision"] == RETEST for row in output)
    return {
        **classifier.evaluate(holdout),
        "summary": f"{len(output)} 件待调，其中 {retest} 件须在返调前上台架复测。",
        "rows": output,
        "notes": [
            "加权票占比用于分流，并非校准概率。",
            "独立留出混淆矩阵以真实类别为行、模型预测为列，统计全部留出件的模型方向。",
        ],
    }
