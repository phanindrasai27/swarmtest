# swarmtest

`swarmtest` is a Python test-generation harness for maintainers who want evidence before accepting a generated test. It assigns work to separate Git worktrees, runs each candidate on its own, checks it with the combined suite, and measures whether it fails against deliberate small code changes. It records the decision for each ticket instead of counting every generated file as a success. The idea of using worker queues and worktrees for agent-written tests is not new; the focus here is making acceptance decisions observable.

## Run the offline demo

Use Python 3.10, Git and a virtual environment. No model API, key, or private input is needed for the demo or test suite.

```sh
python -m pip install '.[study]'
python -m pytest
swarmtest demo --keep
```

The installed demo builds a temporary toy repository and uses a scripted stand-in rather than a model. It planned 13 tickets, kept 12 test files, quarantined one test at the mutation gate because it killed none of the 3 mutants injected into it, and passed the final suite. One merged test had no mutants injected at all (0 of 0) and carries a note saying so instead of a score. `end_of_run_scored` is 0 for this run: a gate-on run scores every test before it merges, so nothing is left to score when the queue drains. [The sanitized demo report](evidence/offline-demo.json) records the counts and per-ticket states. `--keep` prints the paths to the full local report and event log. Omit it to clean up the demo's temporary files after the run.

## Use the harness on code you control

Start by listing the functions the harness will consider:

```sh
swarmtest plan --target ./trusted-project
```

`swarmtest run --help` documents the scripted and command-line backends. The `study` command can compare configurations and optionally measure coverage. The checked-in demo tests the harness's mechanics and does not show that mutation gates improve real test suites, that a swarm beats one agent, or that the approach scales to large projects. Exploratory results lacking the runnable evidence needed for this release are deliberately excluded.

## Limits

- Generated tests and the project under test execute as your current user. Git worktrees separate checkouts, not credentials, the network, or the operating system. Review generated code and use a separate environment without secrets for model-backed experiments.
- A passing test may still be weak. Mutation checks cover only the changes the harness tries, and some code has no supported mutations.
- This is a Python and pytest harness. It is not a security scanner or an unattended code-review service.

[Contributing](CONTRIBUTING.md) · [Changelog](CHANGELOG.md) · [MIT license](LICENSE)
