# Failures and aborted runs

No run has been attempted, so this file is empty by construction — **not** a clean result.

Rule: every aborted, OOM, timed-out or thermally-throttled attempt is appended here with `run_id`, stage, cell, symptom, and the raw log path. Rows are append-only; a later successful rerun does not delete its predecessor. Failed cells are evidence about the deployment envelope and are expected to be cited in the Stage-4 ADR.

| run_id | stage | cell | symptom | raw log | disposition |
|---|---|---|---|---|---|
| — | — | — | no runs executed | — | — |
