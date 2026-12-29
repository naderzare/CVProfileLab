"""Compare three scoring scales and two response formats on unchanged applicants."""

from experiments import Parameters
from src.experiments.analysis import analyze_scores as analyze
from src.experiments.evidence import evaluate, score_cases
from src.profile_builder import calibration_cases


def build(root, params):
    bases = calibration_cases(root, "baseline", params.profiles)
    return score_cases(root, bases, ("integer_10", "decimal_10", "integer_100"),
                       ("score_only", "score_with_reason"))
