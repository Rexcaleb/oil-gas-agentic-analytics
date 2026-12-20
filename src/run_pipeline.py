r"""Run the whole pipeline with one command.

    .venv\Scripts\python src\run_pipeline.py              clean, build the database, detect, write the briefing
    .venv\Scripts\python src\run_pipeline.py --download   also download fresh data first
    .venv\Scripts\python src\run_pipeline.py --postgres   also copy the database into PostgreSQL
    .venv\Scripts\python src\run_pipeline.py --no-report  skip the briefing (it needs Ollama and takes a few minutes)

It stops at the first step that fails, so a broken step never feeds bad data to the next one.
"""
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"


def plan(argv):
    """The ordered list of (label, script) steps for these options."""
    steps = []
    if "--download" in argv:
        steps.append(("Download data", "download.py"))
    steps += [("Clean data", "clean.py"), ("Build database and views", "build_db.py"), ("Detect anomalies", "detect.py")]
    if "--postgres" in argv:
        steps.append(("Copy to PostgreSQL", "load_postgres.py"))
    if "--no-report" not in argv:
        steps.append(("Write briefing", "report.py"))
    return steps


def main(argv=None, run=subprocess.run):
    argv = sys.argv[1:] if argv is None else argv
    steps = plan(argv)
    started = time.time()
    for number, (label, script) in enumerate(steps, 1):
        print(f"\n=== Step {number} of {len(steps)}: {label} ===", flush=True)
        result = run([sys.executable, str(SRC / script)], cwd=ROOT)
        if result.returncode != 0:
            print(f"\nStopped: '{label}' failed (exit code {result.returncode}). Fix it and run again.")
            return result.returncode
    print(f"\nPipeline finished: {len(steps)} steps in {time.time() - started:.0f} seconds.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
