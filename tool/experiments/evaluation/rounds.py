"""Ask the configured model for several rounds of both model arms, and log every call.

  PYTHONPATH=. python ../experiments/evaluation/rounds.py 1-10      # calls the model
  PYTHONPATH=. python ../experiments/evaluation/rounds.py replay    # no model, no network

Existing rounds are kept. Three rounds run at once. A round is asked again only when a call failed
on the way (network, rate limit, time-out); a poor or unreadable answer is a result and stays.
The log of a repeated attempt is kept next to the final one.

`replay` rebuilds every stored round from logs/calls and compares the proposals.
"""

import json
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "obligation-pilot")]
from names import REPO  # noqa: E402
from record import CALLS, Recorder, calls, environment, paced, playback, run  # noqa: E402
from suites import PROPOSALS  # noqa: E402

ARMS = ("proposed", "direct")
BUDGET = 103_000  # Tokens in one round of the proposed method.
TRANSPORT = ("HTTP", "Timeout", "Connect", "Read", "Write", "Protocol", "Network", "Pool")
ATTEMPTS = 3


def request(arm, config, **options):
    if arm == "direct":
        import direct

        return direct.request(config, options.pop("budget", BUDGET), **options)
    options.pop("plan", None)
    import llm

    options.pop("budget", None)
    return llm.request(config, **options)


def failures(document):
    """Calls that never produced an answer, by error name."""
    return [e for e in document["errors"] if any(word in e for word in TRANSPORT)]


def ask(arm, number):
    """One round in its own process. Prints one line; the exit code tells if it is complete."""
    from dotenv import load_dotenv

    from app.adapters.llm import LLMConfig

    load_dotenv(REPO / "tool/backend/.env")
    for attempt in range(1, ATTEMPTS + 1):
        suffix = "" if attempt == 1 else f"-attempt{attempt}"
        recorder = Recorder(f"{arm}-{number}{suffix}")
        config = LLMConfig.from_env()
        document = request(arm, config, on_exchange=recorder, transport=paced())
        recorder.close()
        document["log"] = recorder.packed.name
        document["sources_sha256"] = environment()["sources_sha256"]
        broken = failures(document)
        if not broken:
            text = json.dumps(document, ensure_ascii=False, indent=1) + "\n"
            (PROPOSALS / f"{arm}-{number}.json").write_text(text)
            usage = document["usage"]
            print(
                f"{arm}:{number} ok, attempt {attempt}, {usage['calls']} calls, "
                f"{usage['tokens']} tokens, {document['seconds']}s, "
                f"unreadable replies {len(document['errors'])}"
            )
            return 0
        print(f"{arm}:{number} attempt {attempt}: {len(broken)} calls failed, e.g. {broken[0]}")
        time.sleep(20 * attempt)
    return 1


def start(job):
    arm, number = job
    if (PROPOSALS / f"{arm}-{number}.json").exists():
        return f"{arm}:{number} kept"
    done = subprocess.run(
        [sys.executable, __file__, "ask", arm, str(number)],
        check=False,
        capture_output=True,
        text=True,
        timeout=1800,
    )
    lines = done.stdout.strip().splitlines()
    if done.returncode and not lines:
        lines = [f"{arm}:{number} stopped: {done.stderr.strip().splitlines()[-1][:200]}"]
    return "\n".join(lines)


def replay(name):
    """Whether the logged replies lead to the stored proposals again."""
    from app.adapters.llm import LLMConfig

    arm = name.split("-")[0]
    stored = json.loads((PROPOSALS / f"{name}.json").read_text())
    log = stored["log"].removesuffix(".jsonl.gz")
    sent = calls(log)[0]["request"]
    field = "max_tokens" if "max_tokens" in sent else "max_completion_tokens"
    config = LLMConfig(
        base_url="http://localhost",  # Never contacted; the transport answers.
        model=sent["model"],
        token_field=field,
        output_limit=sent[field],
        reasoning_effort=sent.get("reasoning_effort"),
        enable_thinking=sent.get("chat_template_kwargs", {}).get("enable_thinking"),
    )
    again = request(arm, config, budget=10**9, plan=stored.get("plan"), transport=playback(log))
    return again["raw"] == stored["raw"]


def main(argument):
    if argument == "replay":
        names = sorted(
            p.stem for arm in ARMS for p in PROPOSALS.glob(f"{arm}-*.json") if p.is_file()
        )
        wrong = [n for n in names if not replay(n)]
        print(f"{len(names) - len(wrong)}/{len(names)} rounds rebuilt from {CALLS.name}/", wrong)
        return bool(wrong)
    first, _, last = argument.partition("-")
    numbers = range(int(first), int(last or first) + 1)
    PROPOSALS.mkdir(exist_ok=True)
    with run("rounds", budget=BUDGET) as record, ThreadPoolExecutor(3) as pool:
        record["rounds"] = []
        for line in pool.map(start, [(a, n) for a in ARMS for n in numbers]):
            record["rounds"].append(line)
            print(line, flush=True)
    return 0


if __name__ == "__main__":
    if sys.argv[1] == "ask":
        sys.exit(ask(sys.argv[2], int(sys.argv[3])))
    sys.exit(main(sys.argv[1]))
