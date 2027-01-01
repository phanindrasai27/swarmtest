"""Pin the exact public functions found in an offline sample package."""

from pathlib import Path

from swarmtest import cli


def test_plan_sample(capsys):
    target = Path(__file__).parent / "fixtures" / "planner-sample"
    assert cli.main(["plan", "--target", str(target)]) == 0
    lines = capsys.readouterr().out.strip().splitlines()
    assert lines[-1] == "3 tickets"
    names = [line.split()[0] for line in lines[:-1] if line.strip()]
    assert sorted(names) == [
        "sample.counts.Counter.reset",
        "sample.counts.double",
        "sample.counts.increment",
    ]
