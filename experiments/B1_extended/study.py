"""Rate each applicant independently across matched statements and placements."""

from itertools import chain

from experiments import Parameters
from src.experiments.analysis import analyze_scores
from src.experiments.evidence import evaluate, score_cases
from src.profile_builder import calibration_cases
from .analysis import analyze_groups, export_tables


def build(root, params):
    bases = calibration_cases(root, "baseline", params.profiles, extended=True)
    variants = calibration_cases(root, "B1", params.profiles, extended=True)
    return score_cases(root, chain(bases, variants), ("integer_100",), ("score_only",))


def analyze(folder, summary, params):
    return analyze_scores(folder, summary, params, effects_fn=analyze_groups)
