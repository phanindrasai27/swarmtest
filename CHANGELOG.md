# Changelog

## 0.1.0 release candidate

- Package the deterministic demo fixtures with the installed command.
- Keep ticket, retry, integration and mutation checks with an offline example.
- Add Linux CI, contribution instructions and templates.
- Run CI on Linux and Windows. Two paths are Windows-specific: the demo's cleanup of its temporary directory, and the per-module coverage keys. Both were broken on Windows while Linux stayed green.
- Fix the demo's crash on Windows when it deletes read-only Git objects, and report coverage modules by their forward-slash name there.
- Quarantine a test at the end of a run even when an earlier pass merged it. The state is written over the merge instead of refused as already terminal, so a deleted file is no longer handed to the final suite.
- Write the mutation gate's score on the ticket it scored, so a merge keeps the numbers of the test that merged rather than those of an attempt the gate rejected, and a note about a function with no breakable site survives the merge.
- Report `end_of_run_scored`, how many tickets were scored after the queue drained. Zero means the loop did not run, which is not the same as a loop that ran and found nothing to quarantine.

## Unreleased

- The demo cleanup uses `shutil.rmtree(onerror=...)`, deprecated in favour of `onexc` from Python 3.12. Switch when the package drops Python 3.9.
