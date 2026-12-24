# Changelog

## 0.1.0 release candidate

- Package the deterministic demo fixtures with the installed command.
- Keep ticket, retry, integration and mutation checks with an offline example.
- Add Linux CI, contribution instructions and templates.
- Run CI on Linux and Windows. Two paths are Windows-specific: the demo's cleanup of its temporary directory, and the per-module coverage keys. Both were broken on Windows while Linux stayed green.
- Fix the demo's crash on Windows when it deletes read-only Git objects, and report coverage modules by their forward-slash name there.

## Unreleased

- The demo cleanup uses `shutil.rmtree(onerror=...)`, deprecated in favour of `onexc` from Python 3.12. Switch when the package drops Python 3.9.
