# Registry verification log — 2026-12-13 (UTC-08:00)

Evidence backing every `checkpoint_revision`, `release_date`, `license_url` and (where readable) `attention_geometry` / `context_contract` cell in `model-evidence-registry.md`. Nothing here is inferred: each row is the response of the command printed above it.

Probe environment: macOS/Linux shell, `curl 8.x`, no Hugging Face token in the environment. A token would change the gated-repo results below (see §3) — record the token's presence or absence whenever this log is refreshed.

## 1. Model metadata (`GET https://huggingface.co/api/models/<id>`)

```
$ curl -sS https://huggingface.co/api/models/Qwen/Qwen3.8-27B
{'id': 'Qwen/Qwen3.8-27B', 'sha': '37561816e66b5b9153b1b64c10968c18c1e6f4a0',
 'lastModified': '2026-11-07T04:42:17.000Z', 'createdAt': '2026-08-05T08:22:59.000Z',
 'pipeline_tag': 'image-text-to-text', 'gated': False, 'downloads': 4042138}
license: apache-2.0 (cardData.license; tags ['license:apache-2.0'])
files present: LICENSE, README.md, config.json, generation_config.json

$ curl -sS https://huggingface.co/api/models/meta-llama/Meta-Llama-3-70B
{'id': 'meta-llama/Meta-Llama-3-70B', 'sha': 'c82494877ce7f6d7d317c56ec081328e382c72fe',
 'createdAt': '2024-04-17T09:25:54.000Z', 'lastModified': '2024-09-27T15:52:49.000Z',
 'license': 'llama3', 'gated': 'manual'}

$ curl -sS https://huggingface.co/api/models/meta-llama/Llama-2-70b-hf
{'id': 'meta-llama/Llama-2-70b-hf', 'sha': '3aba440b59558f995867ba6e1f58f21d0336b5bb',
 'createdAt': '2023-07-11T08:56:34.000Z', 'lastModified': '2024-04-17T08:40:41.000Z',
 'license': 'llama2', 'gated': 'manual'}

$ curl -sS https://huggingface.co/api/models/mistralai/Mixtral-8x7B-v0.1
{'id': 'mistralai/Mixtral-8x7B-v0.1', 'sha': 'fc7ac94680e38d7348cfa806e51218e6273104b0',
 'createdAt': '2023-12-01T09:42:00.000Z', 'lastModified': '2025-07-24T16:40:21.000Z',
 'license': 'apache-2.0', 'gated': False}
```

`createdAt` is the repository's first-commit date, not the vendor's announcement date. The registry's `release_date` carries the vendor announcement date where the manuscript cites one, and the repository date here where it does not; the two are never merged into one field.

## 2. Configuration reads (`GET https://huggingface.co/<id>/raw/main/config.json`)

```
$ curl -sSL https://huggingface.co/mistralai/Mixtral-8x7B-v0.1/raw/main/config.json
architectures MixtralForCausalLM · num_hidden_layers 32 · hidden_size 4096
num_attention_heads 32 · num_key_value_heads 8 · max_position_embeddings 32768
torch_dtype bfloat16 · num_local_experts 8 · num_experts_per_tok 2

$ curl -sSL https://huggingface.co/Qwen/Qwen3.8-27B/raw/main/config.json   (fields under text_config)
num_hidden_layers 64 · hidden_size 5120 · num_attention_heads 24
num_key_value_heads 4 · head_dim 256 · max_position_embeddings 262144 · dtype bfloat16
layer_types: 64 entries — Counter({'linear_attention': 48, 'full_attention': 16})
full_attention_interval 4 · partial_rotary_factor 0.25 · rope_theta 10000000
```

Two manuscript claims are **confirmed** by these reads:

- Ch 7 §3 (`ch07 L108`): *16 full-attention layers, four KV-heads per layer, head dimension 256* — `layer_types` counts 16 `full_attention` of 64, `num_key_value_heads` is 4, `head_dim` is 256.
- Ch 3 §3 (`ch03 L94`): Mixtral *32 layers, hidden 4096, GQA with 8 KV-heads × 128* — `32 / 4096 / num_key_value_heads 8`, and `4096 / 32 heads = 128` head_dim. The pinned revision the chapter cites (`fc7ac94`) is the prefix of the repository `sha` above.

## 3. Gated repositories — configuration NOT re-verified

```
$ curl -sS -o /dev/null -w "%{http_code}" https://huggingface.co/meta-llama/Meta-Llama-3-70B/raw/main/config.json
401
$ curl ... https://huggingface.co/meta-llama/Llama-2-70b-hf/raw/main/config.json
401
```

Both Llama repositories are `gated: manual`; without an accepted-licence token the config is not readable. Their `attention_geometry` and `context_contract` cells therefore rest on the manuscript's existing `[1P][FACT]` citations (80 layers, 64 query heads, 8 KV heads, head_dim 128) and are marked `NOT RE-FETCHED` in the registry rather than re-asserted here. This is the one place in the registry where a cell is carried forward on the book's earlier verification instead of this pass's — and it is labelled as such, not silently upgraded.

## 4. What this log does NOT establish

- No throughput, latency, memory or quality number. Those need a run (`benchmarks/model_currency/protocol.md`); none exists.
- No licence *compliance* opinion. `license_url` points at the card's licence link; whether a deployment may redistribute weights is a separate legal question.
- No claim that a pinned revision will still be the tip tomorrow. A pin is a point-in-time coordinate; `source_access_date` says when it was read.

> Refresh rule: re-run §1–§3 before publishing any edition that quotes a revision here, and append a dated section rather than editing these lines.
