"""The command line: every subcommand, both exit codes, and the guards that refuse.

cli.py is what CONTRIBUTING tells a stranger to run, and it was at 16% (issue #2).
The paths that matter are the ones a contributor's change would break: the exit
code a shell script reads, the JSON a script parses, the guards that refuse a
backend with no command, and the demo's cleanup, which is where the Windows crash
lived because only the happy path had ever been exercised.
"""
import argparse
import json
import os
import stat
from pathlib import Path

import pytest

from conftest import CASES
from swarmtest import cli


def cases_file(tmp_path, cases=None):
    path = tmp_path / "cases.json"
    path.write_text(json.dumps(CASES if cases is None else cases))
    return path


def test_a_command_that_is_not_one_exits_two(capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main([])

    assert exc.value.code == 2
    assert "required" in capsys.readouterr().err


def test_plan_lists_every_function_with_its_file(repo, capsys):
    assert cli.main(["plan", "--target", str(repo)]) == 0

    out = capsys.readouterr().out
    assert "m.add  (m.py)" in out
    assert "3 tickets" in out


def test_run_prints_the_report_as_json_and_returns_zero_when_the_suite_passes(repo, tmp_path, capsys):
    scratch = tmp_path / "run"
    code = cli.main(["run", "--target", str(repo), "--scratch", str(scratch),
                     "--cases", str(cases_file(tmp_path)), "--no-mutation", "--json"])

    assert code == 0
    report = json.loads(capsys.readouterr().out)
    assert report["final_suite_passed"] is True
    assert (scratch / "report.json").exists()


def test_run_prints_a_summary_and_its_paths_without_json(repo, tmp_path, capsys):
    scratch = tmp_path / "run"
    code = cli.main(["run", "--target", str(repo), "--scratch", str(scratch),
                     "--cases", str(cases_file(tmp_path)), "--no-mutation"])

    assert code == 0
    out = capsys.readouterr().out
    assert f"report: {scratch / 'report.json'}" in out
    assert f"events: {scratch / 'events.jsonl'}" in out


def test_run_returns_one_when_nothing_survives_to_a_passing_suite(tmp_path, capsys):
    from conftest import make_repo

    one = make_repo(tmp_path / "one", {"m.py": "def add(a, b):\n    return a + b\n"})
    wrong = {"add": [{"args": [1, 2], "expected": 99}]}
    code = cli.main(["run", "--target", str(one), "--scratch", str(tmp_path / "run"),
                     "--cases", str(cases_file(tmp_path, wrong)), "--no-mutation", "--json"])

    assert code == 1
    report = json.loads(capsys.readouterr().out)
    assert report["final_suite_passed"] is False
    assert report["counts"] == {"failed": 1}


def test_the_cli_backend_needs_a_command(repo):
    with pytest.raises(SystemExit) as exc:
        cli.main(["run", "--target", str(repo), "--backend", "cli"])

    assert "--backend cli needs --model-cmd" in str(exc.value.code)


def test_the_api_backend_needs_a_model(repo, tmp_path):
    with pytest.raises(SystemExit) as exc:
        cli.main(["study", "--target", str(repo), "--backend", "api",
                  "--ablations", "full", "--scratch", str(tmp_path / "s")])

    assert "--backend api needs --model" in str(exc.value.code)


def test_the_study_backend_needs_a_command(repo, tmp_path):
    with pytest.raises(SystemExit) as exc:
        cli.main(["study", "--target", str(repo), "--backend", "cli",
                  "--ablations", "full", "--scratch", str(tmp_path / "s")])

    assert "--backend cli needs --model-cmd" in str(exc.value.code)


def test_study_runs_the_named_ablation_and_prints_a_table(repo, tmp_path, capsys):
    scratch = tmp_path / "study"
    code = cli.main(["study", "--target", str(repo), "--scratch", str(scratch),
                     "--cases", str(cases_file(tmp_path)), "--ablations", "full",
                     "--limit", "1", "--no-flaky-check", "--mutation-limit", "1"])

    assert code == 0
    out = capsys.readouterr().out
    assert "full" in out
    assert f"scratch: {scratch}" in out


def test_study_ignores_an_ablation_name_it_does_not_know(repo, tmp_path, capsys):
    code = cli.main(["study", "--target", str(repo), "--scratch", str(tmp_path / "study"),
                     "--cases", str(cases_file(tmp_path)), "--ablations", "no-such-arm",
                     "--limit", "1", "--no-flaky-check", "--json"])

    assert code == 0
    assert "no-such-arm" not in capsys.readouterr().out


def test_build_demo_repo_writes_the_fixtures_and_commits_them(tmp_path):
    dest = cli.build_demo_repo(tmp_path / "target")

    assert (dest / "toylib.py").read_text() == (cli.FIXTURES / "toylib.py").read_text()
    assert (dest / "cases.json").exists()
    assert (dest / "README.md").exists()
    assert (dest / ".git").is_dir()


class _StubSwarm:
    """A swarm that writes the report cmd_demo reads, so the cleanup is the thing under test."""

    written = []

    def __init__(self, config):
        self.config = config

    def run(self):
        scratch = Path(self.config.scratch)
        scratch.mkdir(parents=True, exist_ok=True)
        report = {"run_id": "20260101-000000", "target": str(self.config.target),
                  "workers": self.config.workers, "duration_s": 0.1, "planned": 1,
                  "counts": {"merged": 1}, "final_suite_passed": True, "final_files": ["t"],
                  "tickets": []}
        (scratch / "report.json").write_text(json.dumps(report))
        return report


def _demo_args(**overrides):
    values = {"workers": 1, "mutation_limit": 0, "no_mutation": True, "keep": False}
    values.update(overrides)
    return argparse.Namespace(**values)


def test_the_demo_removes_its_own_temporary_root(tmp_path, monkeypatch, capsys):
    root = tmp_path / "demo-root"
    monkeypatch.setattr(cli.tempfile, "mkdtemp", lambda prefix="": str(root))
    monkeypatch.setattr(cli, "Swarm", _StubSwarm)

    assert cli.cmd_demo(_demo_args()) == 0
    assert not root.exists()
    assert "report:" not in capsys.readouterr().out


def test_the_demo_keeps_its_root_and_prints_the_paths_when_asked(tmp_path, monkeypatch, capsys):
    root = tmp_path / "demo-root"
    monkeypatch.setattr(cli.tempfile, "mkdtemp", lambda prefix="": str(root))
    monkeypatch.setattr(cli, "Swarm", _StubSwarm)

    assert cli.cmd_demo(_demo_args(keep=True)) == 0
    assert (root / "run" / "report.json").exists()
    assert f"report: {root / 'run' / 'report.json'}" in capsys.readouterr().out


def test_the_demo_removes_a_read_only_file_instead_of_dying_on_it(tmp_path):
    """The handler on the file that made Windows crash.

    This cannot fail on Linux and is not skipped for it: unlink removes a read-only
    file here whatever its mode, so the assertion covers the handler and not the
    platform. The proof that the handler is reached where it matters is the windows
    CI job, which runs `swarmtest demo` and would fail on a regression. Do not try to
    make this reproduce the Windows error; assert the wiring instead, below.
    """
    read_only = tmp_path / "read-only.txt"
    read_only.write_text("written by git, mode 0444 on a Windows checkout")
    os.chmod(read_only, stat.S_IREAD)

    cli._remove_readonly(os.unlink, str(read_only), None)

    assert not read_only.exists()


def test_python_dash_m_runs_the_same_command_line(repo, monkeypatch):
    """__main__.py is three lines and the only entry point that is not the console script.

    Run in process rather than in a subprocess: a subprocess would prove the module
    starts and would leave these three lines uncovered, which is the gap this closes.
    """
    import runpy
    import sys

    seen = {}

    def fake_main(argv=None):
        seen["argv"] = argv
        return 0

    monkeypatch.setattr(cli, "main", fake_main)
    monkeypatch.setattr(sys, "argv", ["swarmtest", "plan", "--target", str(repo)])

    with pytest.raises(SystemExit) as exc:
        runpy.run_module("swarmtest", run_name="__main__")

    assert exc.value.code == 0
    assert seen["argv"] is None


def test_the_demo_wires_the_read_only_handler_into_rmtree(tmp_path, monkeypatch):
    """The Windows fix is one keyword argument, and nothing else in the suite sees it.

    Deleting `onerror=_remove_readonly` from cmd_demo brings the Windows crash back and
    leaves every other test green, because a read-only file deletes on Linux anyway.
    So this asserts what rmtree was called with rather than what happens to a file: the
    wiring is the thing under test, and it is testable on every platform.
    """
    root = tmp_path / "demo-root"
    monkeypatch.setattr(cli.tempfile, "mkdtemp", lambda prefix="": str(root))
    monkeypatch.setattr(cli, "Swarm", _StubSwarm)
    calls = []

    def fake_rmtree(path, **kwargs):
        calls.append((path, kwargs))

    monkeypatch.setattr(cli.shutil, "rmtree", fake_rmtree)

    assert cli.cmd_demo(_demo_args()) == 0
    assert len(calls) == 1
    assert calls[0][0] == root
    assert calls[0][1] == {"onerror": cli._remove_readonly}
