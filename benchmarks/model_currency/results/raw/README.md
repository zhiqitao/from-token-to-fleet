# results/raw — one JSONL per run_id

Empty. No measurement exists; nothing in the manuscript may cite this directory until a file appears here.

File contract (see `../protocol.md` §3): `<run_id>.jsonl`, one JSON object per request with `run_id`, `model_revision`, `input_tokens`, `first_token_ts`, `last_token_ts`, `status`, `quality_pass`, `peak_allocated_bytes`, `request_ts`, `output_tokens`. Companion `<run_id>.meta.json` records runtime build, driver, power mode and ambient temperature.

Placeholders are not measurements. A zero-row file or a synthesised row is a fabrication and must not be committed.
