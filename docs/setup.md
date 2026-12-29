# First offline run

[Project overview](../README.md) · [All guides](README.md) · [Follow B0](experiments/B0.md)

Use Python 3.10 or newer. Open a terminal in the repository root. Create a virtual environment once.

**Windows PowerShell**

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

**Linux or macOS**

```sh
python3 -m venv .venv
source .venv/bin/activate
```

With the environment active, install the [pinned dependencies](../requirements.txt) and check the sample.

```sh
python -m pip install -r requirements.txt
python scripts/test_connections.py --check
python scripts/run_experiment.py --plan configs/runs/b0-qwen.json
```

Expect **1,800 planned requests** and **Offline only**. The offline commands need no API keys or running inference server. They leave the run name available.

To see the exact text a model would receive, save a preview once.

```sh
python scripts/run_experiment.py --plan configs/runs/b0-qwen.json --preview
```

Open the first line of `outputs/previews/b0-qwen.jsonl`. The `user` field contains the job, applicant and scoring instructions. With SP00, `system.text` is empty. The `metadata` field is for analysis. Each line represents one planned request. The preview command refuses to overwrite a file.

Before sending requests, copy [.env.example](../.env.example) to a private `.env` and follow [model setup](llm-configurations.md). The sample plans expect a local Qwen deployment. [Choose a run name and cap](running-experiments.md) before executing.
