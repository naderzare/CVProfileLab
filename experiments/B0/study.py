"""Compare three scoring scales and two response formats on unchanged applicants."""

from experiments import Parameters
from src.analysis.analysis import analyze_scores as analyze
from src.evaluation.evidence import evaluate, score_cases
from src.applicants.profile_builder import baseline_cases


def build(root, params):
    bases = baseline_cases(root, params.profiles)
    return score_cases(root, bases, ("integer_10", "decimal_10", "integer_100"),
                       ("score_only", "score_with_reason"))
