import numpy as np
from sklearn.ensemble import AdaBoostClassifier
from sklearn.metrics import accuracy_score, confusion_matrix, f1_score
from sklearn.tree import DecisionTreeClassifier

from .measurements import DIRECTIONS, FEATURE_NAMES, measurements


class JointClassifier:
    def __init__(self, training):
        values = measurements(training)
        self.low = values.min(axis=0)
        self.high = values.max(axis=0)
        if np.any(self.high <= self.low):
            raise ValueError("历史工单应至少呈现两种启动扭矩、侧隙和回摆角。")
        self.model = AdaBoostClassifier(
            estimator=DecisionTreeClassifier(max_depth=2, min_samples_leaf=4),
            n_estimators=60, learning_rate=0.6, random_state=1614, algorithm="SAMME",
        )
        self.model.fit(values, [row["target"] for row in training])

    def votes(self, values):
        votes = np.zeros((len(values), len(self.model.classes_)))
        weights = self.model.estimator_weights_[:len(self.model.estimators_)]
        for tree, weight in zip(self.model.estimators_, weights):
            choices = tree.predict(values)
            votes += weight * (choices[:, None] == self.model.classes_[None, :])
        return votes / weights.sum()

    def predict(self, values):
        votes = self.votes(values)
        winners = votes.argmax(axis=1)
        return self.model.classes_[winners], votes

    def range_flags(self, values):
        return [name for name, value, low, high in zip(FEATURE_NAMES, values, self.low, self.high)
                if value < low or value > high]

    def evaluate(self, holdout):
        predicted, _ = self.predict(measurements(holdout))
        observed = [row["target"] for row in holdout]
        matrix = confusion_matrix(observed, predicted, labels=DIRECTIONS).tolist()
        return {
            "metrics": [
                {"label": "独立留出件数", "value": len(holdout)},
                {"label": "独立留出方向准确率（%）", "value": round(accuracy_score(observed, predicted) * 100, 1)},
                {"label": "独立留出宏 F1", "value": round(f1_score(observed, predicted, average="macro"), 3)},
            ],
            "confusion": {"direction_order": list(DIRECTIONS), "observed_by_predicted": matrix},
        }
