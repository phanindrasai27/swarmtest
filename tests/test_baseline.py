"""The control arm: what it keeps, what it records, and what it does when a reply is bad.

baseline.py is the number every gated figure is compared against, and it had no
test at all (issue #1). The paths that matter are the ones a change would break
silently: a reply that raises, a resumed chunk that must not rewrite what an
earlier chunk kept, a stop-after budget, and the report shape the study reads.
"""
import json
from pathlib import Path

from conftest import CASES
from swarmtest.baseline import _source, run_baseline
from swarmtest.model import ScriptedBackend
from swarmtest.swarm import discover_functions


class RaisingBackend:
    """A backend that fails on the first call and then behaves."""

    name = "raising"

    def __init__(self):
        self.calls = 0

    def write_tests(self, request):
        self.calls += 1
        if self.calls == 1:
            raise RuntimeError("the model returned nothing")
        return "def test_%s():\n    assert True\n" % request.function


class NoStatsBackend:
    """A backend with no stats() attribute at all, which the report has to survive.

    Wrapping rather than subclassing is the point: a subclass inherits stats() and
    the test would pass without ever exercising the branch that checks for it.
    """

    name = "no-stats"

    def __init__(self):
        self.inner = ScriptedBackend(cases=CASES, plan={})

    def write_tests(self, request):
        return self.inner.write_tests(request)


def run(repo, tmp_path, **kwargs):
    backend = kwargs.pop("backend", None) or ScriptedBackend(cases=CASES, plan={})
    return run_baseline(repo, tmp_path / "scratch", backend, mutation_limit=1,
                        pytest_args=(), **kwargs)


def test_the_control_keeps_one_file_per_ticket_and_reports_it(repo, tmp_path):
    report = run(repo, tmp_path)

    assert report["ablation"] == "baseline"
    assert report["counts"] == {"merged": 3, "failed": 0}
    assert report["model_calls"] == 3
    assert report["kept_files"] == 3
    assert report["final_suite_passed"] is True
    assert sorted(f["key"] for f in report["files"]) == ["m.add", "m.is_positive", "m.label"]
    assert all(f["test_file"].startswith("tests/test_m__") for f in report["files"])


def test_the_report_and_the_event_log_are_written_where_the_report_says(repo, tmp_path):
    report = run(repo, tmp_path)

    scratch = tmp_path / "scratch" / "baseline"
    assert Path(report["events"]) == scratch / "events.jsonl"
    assert json.loads((scratch / "report.json").read_text())["counts"] == report["counts"]
    events = [json.loads(line) for line in Path(report["events"]).read_text().splitlines()]
    assert [e["event"] for e in events].count("kept") == 3
    assert events[-1]["event"] == "suite"


def test_a_reply_that_raises_is_recorded_rather_than_ending_the_control(repo, tmp_path):
    report = run(repo, tmp_path, backend=RaisingBackend(), limit=2)

    assert report["counts"] == {"merged": 1, "failed": 1}
    assert report["failures"][0]["key"] == "m.add"
    assert report["failures"][0]["error"].startswith("RuntimeError: the model returned nothing")
    assert report["model_calls"] == 2


def test_a_resumed_chunk_keeps_what_an_earlier_chunk_wrote_without_asking_again(repo, tmp_path):
    first = run(repo, tmp_path, limit=1)
    assert first["model_calls"] == 1

    second = run(repo, tmp_path, resume=True)
    assert second["model_calls"] == 2
    assert second["counts"]["merged"] == 3
    assert second["kept_files"] == 3


def test_stop_after_stops_the_pass_once_the_budget_is_spent(repo, tmp_path):
    report = run(repo, tmp_path, stop_after=1)

    assert report["counts"]["merged"] + report["counts"]["failed"] == 1
    assert report["model_calls"] == 1


def test_a_module_filter_restricts_the_tickets(repo, tmp_path):
    report = run(repo, tmp_path, modules=("nothing.here",))

    assert report["counts"] == {"merged": 0, "failed": 0}
    assert report["model_calls"] == 0
    assert report["final_suite_passed"] is False


def test_a_coverage_failure_is_reported_as_an_error_not_raised(repo, tmp_path):
    report = run(repo, tmp_path, limit=1, package="no_such_package_here")

    assert "error" in report["coverage"]
    assert report["coverage"]["error"].startswith("RuntimeError")


def test_a_backend_with_no_stats_reports_no_request_counts(repo, tmp_path):
    report = run(repo, tmp_path, limit=1, backend=NoStatsBackend())

    assert report["requests"] is None
    assert report["rate_limited"] is None
    assert report["waited_seconds"] is None


def test_the_source_of_a_ticket_is_the_function_and_not_the_file(repo):
    ticket = [t for t in discover_functions(repo) if t.function == "add"][0]
    source = _source(repo, ticket)

    assert source.startswith("def add(a, b):")
    assert "def is_positive" not in source


def test_a_ticket_for_a_function_that_is_not_there_has_no_source(repo):
    ticket = [t for t in discover_functions(repo) if t.function == "add"][0]
    ticket.function = "not_a_function"

    assert _source(repo, ticket) == ""
