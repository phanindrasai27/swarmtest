import json

import pytest

from swarmtest import cli
from swarmtest.swarm import RunConfig, Swarm


@pytest.fixture
def package(tmp_path):
    target = tmp_path / "source"
    pkg = target / "sample"
    pkg.mkdir(parents=True)
    (pkg / "__init__.py").touch()
    (pkg / "counts.py").write_text(
        "def first(): pass\ndef second(): pass\nclass Counter:\n    def reset(self): pass\n"
    )
    tests = target / "tests"
    tests.mkdir()
    (tests / "test_sample_counts__first.py").touch()
    (tests / "test_counts.py").touch()  # hand-written tests do not identify tickets
    return target


def test_cli_skips_only_generated_files(package, capsys):
    assert cli.main(["plan", "--target", str(package)]) == 0
    out = capsys.readouterr().out
    assert "sample.counts.first" not in out
    assert "sample.counts.second" in out
    assert "sample.counts.Counter.reset" in out
    assert "2 tickets" in out
    assert "1 skipped" in out


def test_skip_before_limit(package, tmp_path):
    cfg = RunConfig(target=package, scratch=tmp_path / "run", backend=None, limit=1)
    assert [t.function for t in Swarm(cfg).plan()] == ["second"]
    events = map(json.loads, (cfg.scratch / "events.jsonl").read_text().splitlines())
    assert next(e for e in events if e["event"] == "planned")["skipped"] == 1


def test_custom_directory_and_method_name(package, tmp_path):
    (package / "checks").mkdir()
    (package / "checks/test_sample_counts__Counter_reset.py").touch()
    cfg = RunConfig(target=package, scratch=tmp_path / "run", backend=None, test_dir="checks")
    assert {t.function for t in Swarm(cfg).plan()} == {"first", "second"}
