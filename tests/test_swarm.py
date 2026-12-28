import json

from conftest import CASES, make_repo
from swarmtest.model import ScriptedBackend
from swarmtest.swarm import RunConfig, Swarm, discover_functions


def run_swarm(repo, tmp_path, plan, workers=2, mutation=False, flaky_check=False, **kwargs):
    config = RunConfig(
        target=repo,
        scratch=tmp_path / "run",
        backend=ScriptedBackend(cases=CASES, plan=plan),
        workers=workers,
        mutation=mutation,
        flaky_check=flaky_check,
        **kwargs,
    )
    return Swarm(config).run()


def states(report):
    return {ticket["key"]: ticket for ticket in report["tickets"]}


def test_discovery_finds_the_public_functions(repo):
    keys = sorted(ticket.key for ticket in discover_functions(repo))
    assert keys == ["m.add", "m.is_positive", "m.label"]


def test_a_clean_run_merges_everything_and_the_suite_passes(repo, tmp_path):
    report = run_swarm(repo, tmp_path, plan={})

    assert report["counts"] == {"merged": 3}
    assert report["final_suite_passed"] is True
    assert len(report["final_files"]) == 3


def test_a_hallucinated_import_is_retried_and_then_merged(repo, tmp_path):
    report = run_swarm(repo, tmp_path, plan={"label": ["hallucinated", "strong"]})
    ticket = states(report)["m.label"]

    assert ticket["state"] == "merged"
    assert ticket["attempts"] == 1


def test_a_file_that_never_names_the_function_is_caught_before_pytest(repo, tmp_path):
    report = run_swarm(repo, tmp_path, plan={"label": ["hallucinated"]}, max_retries=2)
    ticket = states(report)["m.label"]

    assert ticket["state"] == "failed"
    assert "never mentions label" in ticket["error"]


def test_retries_are_capped_and_the_ticket_fails(repo, tmp_path):
    report = run_swarm(repo, tmp_path, plan={"label": ["broken"]}, max_retries=2)
    ticket = states(report)["m.label"]

    assert ticket["state"] == "failed"
    assert "per-file pytest failed" in ticket["error"]
    assert ticket["attempts"] == 1


def test_a_test_that_only_passes_with_the_workers_leftovers_is_sent_back(repo, tmp_path):
    """The integration gate, exercised with the mutation gate off so it gets the file."""
    report = run_swarm(repo, tmp_path, plan={"is_positive": ["artifact_dependent", "strong"]},
                       mutation=False)
    ticket = states(report)["m.is_positive"]

    assert ticket["state"] == "merged"
    assert ticket["attempts"] == 1
    events = [json.loads(line) for line in open(report["events"])]
    integration = [
        event for event in events
        if event["event"] == "verify_integration" and event["ticket"] == "m--is_positive"
    ]
    assert integration[0]["passed"] is False  # passed alone, failed merged
    assert integration[-1]["passed"] is True


def test_a_test_that_asserts_nothing_is_quarantined(repo, tmp_path):
    report = run_swarm(repo, tmp_path, plan={"add": ["weak"]}, mutation=True, mutation_limit=2)
    ticket = states(report)["m.add"]

    assert ticket["state"] == "quarantined"
    assert ticket["kill_rate"] == 0.0
    assert "tests/m__add.py" not in report["final_files"]
    assert report["final_suite_passed"] is True


def test_a_real_test_records_a_kill_rate(repo, tmp_path):
    report = run_swarm(repo, tmp_path, plan={}, mutation=True, mutation_limit=2)
    ticket = states(report)["m.is_positive"]

    assert ticket["state"] == "merged"
    assert ticket["kill_rate"] is not None and ticket["kill_rate"] > 0


def test_a_flaky_test_is_sent_back(repo, tmp_path):
    report = run_swarm(repo, tmp_path, plan={"label": ["flaky", "strong"]}, flaky_check=True)
    ticket = states(report)["m.label"]

    assert ticket["state"] == "merged"
    assert ticket["attempts"] == 1  # the first attempt was caught as flaky and redone


def test_resume_keeps_the_previous_run_and_adds_nothing(repo, tmp_path):
    first = run_swarm(repo, tmp_path, plan={})
    config = RunConfig(
        target=repo,
        scratch=tmp_path / "run",
        backend=ScriptedBackend(cases=CASES, plan={}),
        workers=2,
        mutation=False,
        resume=True,
    )
    second = Swarm(config).run()

    assert second["counts"] == first["counts"]
    assert second["final_suite_passed"] is True


def test_a_rate_limit_ends_the_run_without_failing_the_ticket(repo, tmp_path):
    from swarmtest.model import RateLimitExhausted

    class Limited(ScriptedBackend):
        def write_tests(self, request):
            raise RateLimitExhausted("daily budget spent")

    config = RunConfig(
        target=repo, scratch=tmp_path / "run", backend=Limited(cases=CASES, plan={}),
        workers=1, mutation=False, flaky_check=False,
    )
    report = Swarm(config).run()

    assert report["stopped_reason"].startswith("rate limit")
    assert report["counts"].get("queued", 0) >= 1
    assert report["counts"].get("failed", 0) == 0


def test_the_mutation_gate_rejects_a_test_that_kills_nothing(repo, tmp_path):
    report = run_swarm(repo, tmp_path, plan={"add": ["weak"]}, mutation=True, mutation_limit=2)
    ticket = states(report)["m.add"]

    assert ticket["state"] == "quarantined"
    assert "kills none of the" in (ticket["error"] or "")
    assert "tests/test_m__add.py" not in report["final_files"]


def test_the_mutation_gate_keeps_a_test_that_kills_a_mutant(repo, tmp_path):
    report = run_swarm(repo, tmp_path, plan={}, mutation=True, mutation_limit=2)
    ticket = states(report)["m.is_positive"]

    assert ticket["state"] == "merged"
    assert ticket["kill_rate"] and ticket["kill_rate"] > 0
    assert report["mutants_killed"] >= 1
    assert report["yield_per_ticket"] > 0
    # The end-of-run rule only ever sees a merge the gate did not score, so with the
    # gate on no merged ticket may be missing a kill rate. This is the precondition
    # that keeps the comment on `_finalize`'s end-of-run loop true.
    assert all(t["kill_rate"] is not None for t in report["tickets"] if t["state"] == "merged")


def test_the_mutation_gate_catches_the_leftover_dependency_first(repo, tmp_path):
    """With the gate on, a test that never calls the function dies before the merge."""
    report = run_swarm(repo, tmp_path, plan={"is_positive": ["artifact_dependent", "strong"]},
                       mutation=True, mutation_limit=2)
    ticket = states(report)["m.is_positive"]

    assert ticket["state"] == "merged"
    assert ticket["attempts"] == 1
    events = [json.loads(line) for line in open(report["events"])]
    kinds = [e["event"] for e in events if e.get("ticket") == "m--is_positive"]
    assert "rejected_by_gate" in kinds
    # the rejected attempt never reached the integration tree; the merged one did
    assert kinds.index("rejected_by_gate") < kinds.index("verify_integration")


def test_the_end_of_run_rule_quarantines_a_merge_no_gate_scored(repo, tmp_path):
    """The end-of-run rule, reached the way the command line reaches it.

    The gate records a kill rate for every ticket it sees and the end-of-run loop
    skips any ticket that has one, so the only merge it scores is one made without
    a number: a pass run with mutation off, resumed with it on. That pass merges a
    test that asserts nothing, and this one has to quarantine it and still leave a
    suite that passes.
    """
    plan = {"add": ["weak"]}
    first = run_swarm(repo, tmp_path, plan=plan, workers=1, mutation=False)
    assert first["counts"] == {"merged": 3}
    assert states(first)["m.add"]["kill_rate"] is None

    report = run_swarm(repo, tmp_path, plan=plan, workers=1, mutation=True, resume=True)
    ticket = states(report)["m.add"]

    assert ticket["state"] == "quarantined"
    assert ticket["kill_rate"] == 0.0
    assert "removed tests/test_m__add.py" in ticket["note"]
    assert "tests/test_m__add.py" not in report["final_files"]
    assert report["counts"] == {"merged": 2, "quarantined": 1}
    # the deleted file must not be handed to the final run, and the merge it was
    # taken from must not still be counted as kept
    assert report["final_suite_passed"] is True
    assert report["invariants"] == []


def test_a_merge_keeps_the_numbers_of_the_test_that_merged(tmp_path):
    """A rejected attempt's score must not survive on the ticket that replaces it.

    The demo's safe_div row was this: 0 of 3 recorded for a test that killed 3 of 3,
    because the gate wrote its numbers only when it rejected.

    The function here has eight breakable sites, so the gate's three injected mutants
    and the end-of-run four are different totals. That is what makes the assertion
    able to see the difference: a ticket rescored at the end reads `4/4` where the
    gate said `3/3`, and a test that only asked for a non-zero score would pass on
    both. The shared `repo` fixture cannot show it, its functions have three sites
    at most and both totals come out the same.
    """
    target = make_repo(tmp_path / "repo", {
        "s.py": (
            "def score(a, b):\n"
            "    if a > b:\n"
            "        return a * 2 + 1\n"
            "    return b - 1\n"
        ),
    })
    cases = {"score": [{"args": [3, 1], "expected": 7}, {"args": [1, 3], "expected": 2}]}
    config = RunConfig(
        target=target, scratch=tmp_path / "run",
        backend=ScriptedBackend(cases=cases, plan={"score": ["artifact_dependent", "strong"]}),
        workers=1, mutation=True, mutation_limit=4, flaky_check=False,
    )
    report = Swarm(config).run()
    ticket = states(report)["s.score"]

    events = [json.loads(line) for line in open(report["events"])]
    gate = [event for event in events
            if event["event"] == "mutation_gate" and event.get("ticket") == "s--score"]
    assert gate[0]["killed"] == 0  # the attempt the gate threw away
    merged_score = gate[-1]  # the attempt that merged
    assert merged_score["total"] == 3  # the gate's limit, not the end-of-run four

    assert ticket["state"] == "merged"
    assert ticket["attempts"] == 1
    # the number on the ticket is the gate's score for the attempt that merged:
    # not the rejected attempt's zero, and not a rescore at the end of the run
    assert ticket["mutants"] == f"{merged_score['killed']}/{merged_score['total']}"
    assert ticket["kill_rate"] == round(merged_score["rate"], 3)


def test_the_report_separates_no_end_of_run_scoring_from_finding_nothing(repo, tmp_path):
    """0 has to mean the loop did not run, or the field is not worth having."""
    gate_on = run_swarm(repo, tmp_path, plan={}, mutation=True)
    assert gate_on["counts"] == {"merged": 3}
    assert gate_on["end_of_run_scored"] == 0  # every merge was scored by the gate

    plan = {"add": ["weak"]}
    first = run_swarm(repo, tmp_path, plan=plan, mutation=False)
    assert first["end_of_run_scored"] == 0  # mutation off: the loop cannot run
    resumed = run_swarm(repo, tmp_path, plan=plan, mutation=True, resume=True)
    assert resumed["end_of_run_scored"] == 3  # three merges with no rate, all scored


def test_the_repos_own_tests_are_not_counted_as_ours(repo, tmp_path):
    """The integration tree is a checkout of the target, so its suite is not our work.

    Globbing the test directory counted the repo's own files against our ticket
    budget: on jinja that read as 34 files for 32 tickets and tripped the invariant
    on a run that had written 11.
    """
    (repo / "tests").mkdir(exist_ok=True)
    (repo / "tests" / "test_their_own_suite.py").write_text(
        "def test_their_own():\n    assert True\n")

    report = run_swarm(repo, tmp_path, plan={})

    assert report["counts"] == {"merged": 3}
    assert report["final_files"] == sorted(report["final_files"])
    assert len(report["final_files"]) == 3
    assert report["invariants"] == []


def test_a_pair_that_only_fails_together_is_reported_as_a_conflict(repo, tmp_path, monkeypatch):
    """Two files that pass alone and fail together: the gate must name the pair."""
    import swarmtest.swarm as swarm_module

    def fake_run_pytest(tree, files, **kwargs):
        class Result:
            passed = not ("tests/test_m__add.py" in files and "tests/test_m__label.py" in files)
            duration = 0.01
            def tail(self):
                return "2 failed"
        return Result()

    monkeypatch.setattr(swarm_module, "run_pytest", fake_run_pytest)
    config = RunConfig(target=repo, scratch=tmp_path / "run",
                       backend=ScriptedBackend(cases=CASES, plan={}), workers=1,
                       mutation=False, flaky_check=False)
    swarm = swarm_module.Swarm(config)
    swarm.integration = tmp_path / "integration"
    (swarm.integration / "tests").mkdir(parents=True)

    culprits = swarm._minimal_conflict(
        "tests/test_m__add.py",
        ["tests/test_m__add.py", "tests/test_m__label.py", "tests/test_m__is_positive.py"],
    )

    assert sorted(culprits) == ["tests/test_m__add.py", "tests/test_m__label.py"]
