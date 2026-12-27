# Changelog

## 0.1.0 release candidate

- Package the deterministic demo fixtures with the installed command.
- Keep ticket, retry, integration and mutation checks with an offline example.
- Add Linux CI, contribution instructions and templates.
- Run CI on Linux and Windows. Two paths are Windows-specific: the demo's cleanup of its temporary directory, and the per-module coverage keys. Both were broken on Windows while Linux stayed green.
- Fix the demo's crash on Windows when it deletes read-only Git objects, and report coverage modules by their forward-slash name there.
- Quarantine a test at the end of a run even when an earlier pass merged it. The state is written over the merge instead of refused as already terminal, so a deleted file is no longer handed to the final suite.

## Unreleased

- The demo cleanup uses `shutil.rmtree(onerror=...)`, deprecated in favour of `onexc` from Python 3.12. Switch when the package drops Python 3.9.
