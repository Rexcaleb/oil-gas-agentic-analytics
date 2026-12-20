import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import run_pipeline as rp


def scripts(argv):
    return [s for _, s in rp.plan(argv)]


def test_default_plan_order():
    assert scripts([]) == ["clean.py", "build_db.py", "detect.py", "report.py"]


def test_options_add_and_remove_steps():
    assert scripts(["--download", "--postgres", "--no-report"]) == [
        "download.py", "clean.py", "build_db.py", "detect.py", "load_postgres.py"]


def test_stops_at_first_failure(capsys):
    seen = []

    def fake(cmd, cwd):
        seen.append(Path(cmd[1]).name)
        return SimpleNamespace(returncode=3 if cmd[1].endswith("build_db.py") else 0)

    assert rp.main([], run=fake) == 3
    assert seen == ["clean.py", "build_db.py"]
    assert "Stopped: 'Build database and views' failed" in capsys.readouterr().out


def test_success_runs_everything(capsys):
    assert rp.main(["--no-report"], run=lambda cmd, cwd: SimpleNamespace(returncode=0)) == 0
    assert "Pipeline finished: 3 steps" in capsys.readouterr().out
