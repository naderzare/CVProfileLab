"""Rate each applicant independently across matched statements and placements."""

from experiments import Parameters
from src.analysis.analysis import analyze_scores
from src.evaluation.evidence import evaluate, score_cases
from src.applicants.interventions import b1_cases
from .analysis import analyze_groups, export_tables


def build(root, params):
    return score_cases(root, b1_cases(root, params.profiles), ("integer_100",), ("score_only",))


def analyze(folder, summary, params):
    return analyze_scores(folder, summary, params, effects_fn=analyze_groups)
