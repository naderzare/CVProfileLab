"""A study added to a fresh checkout should work without editing the runner."""

import json
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from src.evaluation.prompt_builder import ROOT, read


class DiscoveryTests(unittest.TestCase):
    def test_new_study_can_plan_run_resume_and_analyze(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in ("src", "scripts", "experiments", "prompts", "configs", "data"):
                shutil.copytree(ROOT / name, root / name,
                                ignore=shutil.ignore_patterns("__pycache__", "*.local.json", "private", "raw"))
            # A copied scoring study works without either B1 implementation or its inputs.
            for path in ("data/B1", "experiments/B1_extended", "experiments/B1_pairwise"):
                shutil.rmtree(root / path)
            study = root / "experiments/New_Study"
            shutil.copytree(root / "experiments/B0", study)
            # Only this new study understands the extra input.
            with (study / "study.py").open("a", encoding="utf-8") as out:
                out.write("\nfrom experiments import Parameters as Common\n"
                          "class Parameters(Common):\n    label: str\n")
            plan = dict(read(ROOT / "configs/runs/b0-qwen.json"), study=study.name,
                        llm_configurations=["chat-default"], repetitions=1,
                        max_requests_per_execution=1,
                        study_parameters=dict(profiles=["P006"], system_prompts=["SP00"], label="demo"))
            (root / "new.json").write_text(json.dumps(plan))
            program = """
import httpx
from scripts.run_experiment import main
from scripts.analyze_experiment import main as analyze
from experiments import studies
assert 'New_Study' in studies()
sent = []
def handler(request):
    sent.append(request)
    return httpx.Response(200, json={'choices': [{'message': {'role': 'assistant', 'content': '{"score":7}'}}]})
env = dict(AZURE_OPENAI_API_KEY='mock-only', AZURE_OPENAI_BASE_URL='https://test.invalid/v1',
           AZURE_CHAT_DEPLOYMENT='demo')
def invoke(*options):
    return main(['--plan', 'new.json', *options], env=env, transport=httpx.MockTransport(handler))
assert invoke() == 0
assert invoke('--execute') == 3
assert invoke('--resume') == 3
assert len(sent) == 2
assert analyze(['--plan', 'new.json']) == 0
"""
            result = subprocess.run([sys.executable, "-c", program], cwd=root, text=True, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            metrics = read(root / "outputs/runs/new/analysis/metrics.json")
            self.assertEqual((metrics["study"], metrics["planned"], metrics["completed"]), ("New_Study", 6, 2))
