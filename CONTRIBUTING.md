# Contributing

Start with the README and methodology. All ordinary tests, validation and fixture
experiments are credential-free and must remain so. Do not add live API calls or
automatic weight downloads to pytest, installation hooks or reproducibility checks.

Run `uv sync --locked`, `uv run pytest -q`, `uv run ruff check src tests scripts`,
and `uv run python scripts/freeze_protocol.py`. Use synthetic cases and `.test`
addresses. Add behavioral tests for scoring or policy changes, including false
positives, uncertainty and malformed calls rather than only happy paths.

Never silently change any frozen cases, prompt wording, grading rules or original
evidence. Propose a new version and protocol amendment. Preserve all errors, unexposed
cases and incomplete runs. Separate post-hoc reanalysis from original labels. No
new fixture behavior is evidence of a model or defense's empirical performance.

Before publication run `uv run python scripts/publication_audit.py` and review the
eligible file list and staged diff. Do not include credentials, local process logs,
downloaded runtimes or model weights. Observe the model weights' separate licenses.
