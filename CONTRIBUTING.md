# Contributing

`swarmtest` is a study harness. It generates tests for a target with a model, gates what comes back
through mutation and coverage, and reports what the gating bought against a single-agent baseline.

**Where to start.** The open asks across this family, each with the command that decides it is done, are in [contributing.md](https://github.com/phanindrasai27/evidence/blob/main/contributing.md). This repository's own open asks are the issues labelled [`good first issue`](https://github.com/phanindrasai27/swarmtest/labels/good%20first%20issue), and `kind:` and `size:` on each one say what it is and how long it should take.

## Set up

Python 3.9 or newer and Git. CI runs the suite and the demo on 3.10, which is the version to develop
against, while `pyproject.toml` declares `requires-python = ">=3.9"`. Keep new code working on the
declared floor: a 3.10-only feature would break what the package promises to anyone installing it,
and nothing in CI would notice.

```bash
git clone https://github.com/phanindrasai27/swarmtest.git
cd swarmtest
python -m pip install '.[study]'
```

## Run the tests

```bash
python -m pytest
swarmtest demo
```

`swarmtest demo` is the fastest way to see the whole thing work. It builds a temporary toy repository
and uses a scripted stand-in rather than a model, so it runs offline and needs no key. The sanitized
report it produces is in `evidence/offline-demo.json`; `--keep` prints the paths to the full local
report and event log.

The suite and the demo run on Linux and Windows in CI, as the `linux` and `windows` jobs in
`.github/workflows/check.yml`. Check both jobs before asking for review: a failure that only happens
on Windows is a real failure rather than an environment quirk, and the Windows job is the only place
some of this code is exercised.

## What is where

```
swarmtest/swarm.py      the gated loop: tickets, worktrees, retries, quarantine
swarmtest/study.py      the experiment that compares the gated arm with the baseline
swarmtest/baseline.py   the control: one agent, sequential, no queue, no gates, no retries
swarmtest/model.py      the backends, including the local scripted one the demo uses
swarmtest/mutate.py     mutation scoring, the gate that decides whether a generated test catches anything
swarmtest/coverage.py   the coverage gate
swarmtest/ddmin.py      test minimisation
swarmtest/verify.py     runs pytest on what was generated
swarmtest/worktree.py   the scratch checkouts
tests/                  the suite: 90% of lines covered by
                        `python -m pytest --cov=swarmtest --cov-report=term-missing`, and the
                        uncovered lines sit mostly in swarm.py, core.py and mutate.py
evidence/               sanitized reports that a claim in the docs points at
```

## What a good pull request looks like

- One concern per pull request, with `python -m pytest` passing.
- A change to a gate, a retry, ticket state or a count comes with a small invented fixture.
- Tests must not contact a model provider. Use the local scripted backend, or the fake HTTP server
  in `tests/test_api_backend.py`.
- When you report a surprising result, include the smallest runnable target and the relevant report
  rows, with private paths, source code and keys removed.

## One thing to keep in mind

Generated tests are executable Python. Review them before keeping them, and do not give them access
to secrets.

## Claiming an issue

Comment on the issue with what you plan to do before you start, so two people do not write the same
patch. If your plan changes once you are in the code, say so there.

The code is MIT.
