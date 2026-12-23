"""Check settings offline or send one small synthetic request per selected configuration."""

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def probe(client, tool=False):
    from src.llm import ScoreOnly

    is_text = client.connection.config.output_mode == "text"
    if tool:
        prompt = "Call connection_probe once with no arguments. Do not answer with JSON text."
        tools = [{"name": "connection_probe", "description": "Test tool selection.",
                  "parameters": {"type": "object", "properties": {}, "additionalProperties": False}}]
    else:
        tools = None
        prompt = 'Return only the word OK.' if is_text else 'Return only this JSON object: {"score": 7}'
    result = client.generate([{"role": "user", "content": prompt}],
                             None if is_text else ScoreOnly, tools=tools,
                             context={"purpose": "tool_test" if tool else "connection_test"})
    if tool:
        calls = result.tool_calls
        valid = (result.status == "tool_call" and len(calls) == 1 and
                 calls[0].get("function", calls[0]).get("name") == "connection_probe")
    else:
        valid = result.status == "ok" and (
            result.content.strip() == "OK" if is_text else result.parsed.score == 7
        )
    state = "ok" if valid else result.status
    if not valid and state in ("ok", "tool_call"):
        state = "unexpected_answer"
    print(f"{result.configuration_id}: {state} HTTP={result.http_status} "
          f"{result.latency_ms:.1f}ms reasoning_items={len(result.reasoning)} "
          f"summary_sent={result.reasoning_summary_sent} summary_received={result.reasoning_summary_received} "
          f"reasoning_tokens={result.reasoning_tokens} log={result.request_id}.json")
    if result.error:
        print(f"  {result.error}")
    return valid


def main(argv=None, *, root=ROOT, transport=None):
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--config", help="Send one live probe for this configuration")
    group.add_argument("--all", action="store_true", help="Probe every configuration, including variants")
    group.add_argument("--check", action="store_true", help="Validate JSON and list IDs offline (default)")
    parser.add_argument("--tool", action="store_true", help="Probe a synthetic tool call instead of a score")
    args = parser.parse_args(argv)
    if args.tool and not args.config:
        parser.error("--tool requires --config ID")
    try:
        from src.llm import create_client
        from src.llm.config import load_catalog
    except ImportError:
        parser.error("Install optional dependencies with python -m pip install -r requirements-llm.txt")
    try:
        catalog = load_catalog(root)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    if not args.config and not args.all:
        for name, (model, cfg) in catalog.items():
            print(f"{name:22} {model.api_type:22} {cfg.output_mode}")
        print("Offline catalog check only. Use --config ID to verify a connection.")
        return 0
    passed = True
    for name in ([args.config] if args.config else catalog):
        try:
            client = create_client(name, root=root, transport=transport)
            passed = probe(client, args.tool) and passed
        except (ValueError, OSError) as exc:
            print(f"{name}: {exc}", file=sys.stderr)
            passed = False
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
