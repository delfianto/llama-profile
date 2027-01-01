# AGENTS.md

Operational guide for LLM and coding agents working in this repository.
Last verified: 2026-12-13 against `llama.rs` 0.2.2 and the patched
`llama-server` build `1.1.1-dev (e73bdeb)`.

Read this before changing a profile, prompt, or FlashAlign adapter.

## 1. Purpose

This is a **runtime profile store**, not a model repository.

- It stores the YAML that tells `llama.rs` how to load local GGUF models:
  devices, context, KV cache, batching, sampling, speculative heads, vision
  projectors, LoRA/FlashAlign adapters, servers and ports.
- It stores the shared system prompts used by the ComfyUI prompt and
  captioning services.
- It does **not** store FlashAlign adapter code/artifacts, base model GGUFs,
  vision projectors, MTP heads, or llama.cpp binaries. Those live in
  `/srv/appdata/calico-align`, under `/srv/models`, and in `/usr/bin`. The
  runner profiles still reference adapters through the `flashalign/...`
  symlink.

The repository is public: <https://github.com/delfianto/llama-profile>.
The code is MIT. Profile artifacts and third-party material have separate
terms; see [Licensing](#12-licensing).

The build recipe for the patched engine is a separate repository:
<https://github.com/delfianto/llama.cpp-build>, checked out locally at
`/srv/build/llama-cpp-build`. It contains the FlashAlign AGPL patch.

The FlashAlign-compatible tooling, fitter, and small adapter artifacts live in
another AGPL repository: <https://github.com/delfianto/calico-align>, checked
out locally at `/srv/appdata/calico-align`.

## 2. Agent contract

Follow these rules unless the operator explicitly asks otherwise.

1. **Never commit model weights.** `*.gguf` is ignored globally here. Small
   adapter containers live in `calico-align/artifacts/`, not this repo.
2. **Validate before committing.** Run `llama config <profile> --args` for every
   changed profile. The command must succeed and show the expected model,
   devices, and `lora` path.
3. **Keep FlashAlign adapters model-specific.** A profile's hidden width and
   site shapes must match the target model. Do not point a profile at an
   adapter fitted for another size.
4. **Do not vendor AGPL code.** `profile_gguf.py`, the fitter, and other
   FlashAlign-derived tooling are maintained in `/srv/appdata/calico-align`,
   not this MIT repository.
5. **Preserve source and licence notices.** New adapter profiles derived from
   model weights need a source record and the applicable model terms in
   `/srv/appdata/calico-align/artifacts/<model>/README.md`. The catalog is
   `/srv/appdata/calico-align/docs/README.md`.
6. **Use `git mv` for renames** and update every reference: `example.yaml`,
   `AGENTS.md`, `README.md`, the relevant runner profile, any system prompt
   path, and the CalicoAlign model catalog/artifact docs when an adapter or
   fitter changes.
7. **Do not rewrite history or force-push.** Work on `main`, commit, push.
8. **Ask before large downloads or refits.** Current free space changes; a
   same-quant 31B refit needed a 33 GB stock Q8 file. Check `df -h` first.
9. **Leave the machine clean.** No `llama-server` or wrapper process may remain
   after a test. Check `pgrep -x llama-server`.
10. **This repository uses SHA-256 git objects.** Do not re-initialize it with
    the default SHA-1 format. If a fresh init is unavoidable, use
    `git init --object-format=sha256`.

## 3. Environment facts

| Item | Value |
| --- | --- |
| Working tree | `/srv/appdata/llama` |
| Model root | `/srv/models` |
| Engine binaries | `/usr/bin/llama-server`, `/usr/bin/llama-cli` |
| Wrapper | `/home/geist/.local/bin/llama`, version 0.2.2 |
| Patched engine | `llama-server 1.1.1-dev (build 1, commit e73bdeb)` |
| GPU 0 | RTX 4080, 16 GiB, also drives the desktop |
| GPU 1 | RTX 3060, 12 GiB |
| CPU / RAM | Ryzen 9 9950X, 16 cores / 32 threads; ~60 GiB usable |
| Interconnect | PCIe host bridge, no NVLink |
| Default chat proxy | `127.0.0.1:8080` |
| Vision / assistant services | no port pinned in ComfyUI YAML; pass `--port` at launch |
| ComfyUI prompt service | launcher-selected port (`--port`) |
| FlashAlign adapter symlink | `/srv/models/flashalign -> /srv/appdata/calico-align/artifacts` |
| gguf-py for fitting/conversion | `/srv/build/llama-cpp-build/arch/src/build/llama.cpp-git/src/llama.cpp-git/gguf-py` |
| CalicoAlign code/artifacts (AGPL) | `/srv/appdata/calico-align` |
| Build recipe | `/srv/build/llama-cpp-build` |

The `flashalign` symlink is required: `lora.path` resolves under
`paths.models_dir`, so relative `flashalign/...` paths only work through that
link. Recreate it if it is missing:

```sh
ln -sfn /srv/appdata/calico-align/artifacts /srv/models/flashalign
```

`llama config` canonicalizes the symlink and prints the real repo path. That is
expected.

## 4. Repository layout

```text
bases/
  base.yaml                         machine defaults (paths, compute, engine, sampling)
  gemma4.yaml                       Gemma 4 FlashAlign family defaults (16384 ctx, reasoning off, MTP)
  gemma4-dual.yaml                  Gemma 4 FlashAlign dual-GPU defaults
  rp.yaml                           dual-GPU roleplay defaults (64k, q8_0 KV, DRY, top_k 64)
  rp-single.yaml                    single-GPU roleplay defaults (GPU0, 64k, q8_0 KV, DRY)
  dual-gpu.yaml                     dual-GPU defaults (14:9 split, batch 1024, ubatch 256)
  ornith.yaml                       Ornith family MTP/reasoning defaults
  ornith-dual.yaml                  Ornith 35B dual-GPU defaults
  qwen3.8.yaml                      Qwen3.8/Ternary-Bonsai family defaults (batch 1024, ubatch 256, MTP)
  comfyui.yaml                      ComfyUI defaults + Gemma 4 MTP defaults
  comfyui-captioner.yaml            shared captioner defaults (deterministic, LoRA schema)
  captioner.yaml                    single-GPU dataset captioning defaults
gemma/        gemma4-{e2b,e4b,12b,26b-a4b,31b}.yaml
qwen/         qwen3.5-9b, qwen3.6-35b-a3b-sc117, qwen3.8-27b, qwen4-35b-a3b, qwen4-35b-a3b-loop-{v2.2,mimimo}
bonsai/       bonsai-2.5-27b.yaml
ornith/       ornith-1.5-{9b,35b-a3b}.yaml
gpt/          gpt-oss-20b.yaml
muse/         muse-glimmer-{30b,1.5-30b}.yaml
llama/        llama-3.1-8b.yaml
lfm/          lfm3-1.7b.yaml
minicpm/      minicpm5-15b-a2.5b.yaml
nemotron/     nemotron-cascade-3-30b-a3b.yaml
mistral/      nemochonk-nano-95b-a7b-preview.yaml
comfyui/      assistant, captioner profiles, and dataset captioner daemon registry
rp/           gemma4-*, thedrummer-*, uyu-2-28b.yaml
prompts/
  lora-captioner.md                 shared LoRA dataset caption prompt
  prompt-assistant.md               ComfyUI prompt-assistant prompt
example.yaml                        schema-only reference; no profile inventory
LICENSE                             MIT for this repository's code
README.md                           user-facing technical reference
```

Profiles extend their base chain with relative paths
(`extends: [../bases/<family>.yaml]`); bases in `bases/` extend sibling layers
such as `base.yaml` and `gemma4.yaml`. Redundant prefixes (`base-`, `comfyui-`)
are removed inside `bases/` and `comfyui/`.

The companion `/srv/appdata/calico-align` repository holds the FlashAlign code
and artifacts previously stored in `flashalign/`: `artifacts/` (adapter bundles),
`src/calico_align/` (converter/fitter/probe/benchmark/capability/scale tooling), `scripts/`
(sweep helper), `docs/` (profiles, refit, notices), and its own `licenses/`.

`example.yaml` is a schema reference only, not a profile inventory. The README
and this file list the active runner families; keep them in sync when adding or
removing a profile.

## 5. How a profile works

Precedence, low to high:

1. Built-in defaults.
2. Environment variables (`LLAMA_*`).
3. `bases/base.yaml` — via the profile's `extends:` chain, a sibling base,
   `--base FILE`, or `$LLAMA_CONFIG_DIR/bases/base.yaml`.
4. The model profile.
5. Positional model and CLI `--device`.

Important consequences:

- **YAML beats the environment.** `LLAMA_CTX_SIZE=8192` does not override
  `inference.context_size` in `bases/base.yaml`. Edit the YAML or use a supported CLI
  flag.
- Profiles use explicit relative chains such as `extends: [../bases/gemma4.yaml]`;
  bases in `bases/` extend sibling files (`extends: [base.yaml]`,
  `extends: [gemma4.yaml]`), so machine, family and model layers compose in that
  order. A sibling `base.yaml` is still auto-discovered when present; `--no-base`
  disables that discovery.
- `extra_args` is one argv element per list item. It is not a shell command.
  Quote `"on"`, `"off"`, and numbers.
- `server.host` / `server.port` configure the wrapper's public proxy. They are
  appended after `extra_args` and do not appear in `--args`.
- `paths.model`, `speculative.model`, `vision.projector`, and `lora[].path`
  resolve under `paths.models_dir`. Absolute `lora[].path` values pass through.
- Relative `bin_dir`, `models_dir`, `model_dir`, `prompt.system_file`, and
  `prompt.chat_template_file` resolve from the file that declares them.
- `engine.parallel: 1` keeps the whole context for one request; more slots
  divide the context.

The machine layer is `bases/base.yaml`: `gpu0`, 999 GPU layers, flash attention,
`mmap+mlock`, 32k context, 2048 batch, 16 threads, q4_0 KV, jinja, parallel 1,
temperature 0.7 / top_k 40 / top_p 0.95 / min_p 0.05.

## 6. Profile inventory

Devices `gpu0` / `gpu1` map to `CUDA0` / `CUDA1`. `ctx` is the profile's
override; `base` means it inherits 32768.

### ComfyUI services

| Profile | Model | Device | ctx | Port | Purpose |
| --- | --- | --- | ---: | ---: | --- |
| `comfyui/assistant-e2b.yaml` | Stock Gemma 4 E2B + adapter (0.5) + f16 projector | gpu1 | 131072 | — | Prompt assistant; `prompts/prompt-assistant.md` + MTP |
| `comfyui/captioner-e2b.yaml` | Stock Gemma 4 E2B + adapter (0.5) + f16 projector | gpu0 | 131072 | — | Captioner; `prompts/lora-captioner.md` + MTP |
| `comfyui/captioner-e4b.yaml` | Stock Gemma 4 E4B + adapter (0.5) + f16 projector | gpu0 | 131072 | — | Captioner; `prompts/lora-captioner.md` + MTP |
| `comfyui/captioner-12b.yaml` | Stock Gemma 4 12B + adapter (0.5) + f16 projector | gpu0 | 131072 | — | Captioner; `prompts/lora-captioner.md` + MTP |
| `comfyui/captioner-26b-a4b.yaml` | Stock Gemma 4 26B A4B + adapter (1.2) + f16 projector | gpu0 | 32768 | — | Captioner; `prompts/lora-captioner.md` + MTP |

ComfyUI profiles do not pin a port; choose one at launch (or add a `server:`
block locally). Only one service can bind a given port at a time.

All Gemma 4 profiles — chat, FlashAlign, roleplay finetunes, and ComfyUI — wire
the matching stock `unsloth/gemma-4-*-mmproj-F16.gguf` projector and the
matching Gemma 4 `draft-mtp` head (`draft_max: 1`). `thedrummer-amuse-glummer-
30b.yaml` uses its DFlash2 draft; non-Gemma 4 RP models have no MTP head.

### Dataset captioners

The standalone registry is `comfyui/daemon.yaml`. It points to weights and
projectors under `/srv/models/captioner` and keeps one worker loaded.

| Profile | GPU | ctx |
| --- | --- | ---: |
| `comfyui/joycaption-beta-one.yaml` | RTX 4080 | 65536 |
| `comfyui/gemma4-12b-heretic.yaml` | RTX 4080 | 131072 |
| `comfyui/caprl-qwen3vl-4b.yaml` | RTX 3060 | 65536 |
| `comfyui/opencaption-4b.yaml` | RTX 3060 | 65536 |
| `comfyui/toriigate-0.5.yaml` | RTX 3060 | 131072 |
| `comfyui/qwen3-vl-8b-instruct.yaml` | RTX 3060 | 65536 |

### Chat, FlashAlign, and roleplay

| Profile | Model | Device | ctx | Notes |
| --- | --- | --- | ---: | --- |
| `rp/gemma4-irrlicht-untied-26b-a4b.yaml` | Gemma 4 Irrlicht Untied 26B A4B | gpu0,gpu1 14,9 | 65536 | RP MoE, temp 1.0/min_p 0.0, q8_0 KV, DRY 0.8, MTP |
| `rp/gemma4-lunelight-31b.yaml` | G4 LuneLight v1.1 31B | gpu0,gpu1 14,9 | 65536 | RP dense, temp 0.95, q8_0 KV, DRY 0.8, MTP |
| `rp/gemma4-meromero-26b-a4b.yaml` | G4 MeroMero 26B A4B | gpu0,gpu1 14,9 | 65536 | RP MoE, temp 0.95, q8_0 KV, DRY 0.8, MTP |
| `rp/gemma4-meromero-31b.yaml` | G4 MeroMero v2 31B | gpu0,gpu1 14,9 | 65536 | RP dense, temp 0.9, q8_0 KV, DRY 0.8, MTP |
| `gemma/gemma4-e2b.yaml` | Stock Unsloth E2B + fitted adapter | gpu0 | 16384 | Scale 0.5, MTP head |
| `gemma/gemma4-e4b.yaml` | Stock Unsloth E4B + local fit | gpu0 | 16384 | Scale 0.5, MTP head |
| `gemma/gemma4-12b.yaml` | Stock Unsloth 12B + local fit | gpu0 | 16384 | Scale 0.5, MTP head |
| `gemma/gemma4-26b-a4b.yaml` | Stock Unsloth 26B A4B + Trevor EGA fit | gpu0,gpu1 14,9 | 16384 | Scale 1.2, 90 sites incl. routed experts, MTP head |
| `gemma/gemma4-31b.yaml` | Stock Unsloth 31B + Q8/Q8 fit | gpu0,gpu1 14,9 | 16384 | Scale 1.0, MTP head |
| `qwen/qwen3.8-27b.yaml` | Stock Unsloth Qwen3.8-27B + fit | gpu0,gpu1 14,9 | 16384 | Scale 0.4, reasoning off, embedded MTP |
| `qwen/qwen4-35b-a3b.yaml` | Stock Unsloth Qwen4-35B-A3B + fit | gpu0,gpu1 14,9 | 16384 | Scale 0.7, `n_cpu_moe: 30`, reasoning off, embedded MTP |
| `qwen/qwen4-35b-a3b-loop-v2.2.yaml` | Stock Unsloth Qwen4-35B-A3B + v2.2 `T=3` adapter + fit | gpu0,gpu1 14,9 | 16384 | Scale 0.7, `QWEN4_LOOP_ADAPTER`, PLE on CPU, q8_0 KV, embedded MTP |
| `qwen/qwen4-35b-a3b-loop-mimimo.yaml` | Jakevin SpeedD3-v2 48L MiMiMo + fit | gpu0 | 4096 | Scale 0.7 (40L-fit caveat on blk.24..33), q8_0 KV, `temp 0.6`, `blk.48` MTP v2 |
| `dory/dory2-4b.yaml` | Stock niruai Dory2.0-4B Q4_K_M + CHiPS output fit | gpu0 | base | Scale 3.0, temp 1.0/top_p 0.95, reasoning off |
| `raon/raon-1-nano.yaml` | Stock KRAFTON Raon-1-nano Q4_K_M + classic output fit | gpu0 | base | Scale 2.5, reasoning off |
| `sensenova/sensenova-loop-9b-preview.yaml` | Stock converted Preview Q6_K + rank-4 classic output fit | gpu0 | 16384 | Scale 1.5, temp 0.6/top_p 0.95/top_k 20, reasoning off |
| `gpt/gpt-oss-20b.yaml` | Stock Unsloth GPT-OSS-20B UD-Q4_K_XL + Heretic output fit | gpu0 | 32768 | Scale 1.25, `reasoning_effort=low` |
| `llama/llama-3.1-8b.yaml` | Stock Unsloth Llama 3.1 8B UD-Q8_K_XL + fit | gpu0 | 32768 | Scale 1.0 |
| `muse/muse-glimmer-30b.yaml` | Stock Unsloth Muse-Glimmer-30B + fit | gpu0,gpu1 14,9 | 16384 | Scale 0.4, `reasoning_strength=low` |
| `muse/muse-glimmer-1.5-30b.yaml` | Stock Unsloth Muse-Glimmer-1.5-30B + fit | gpu0,gpu1 14,9 | 16384 | Scale 1.0, `reasoning_effort=low`, DFlash2 draft |
| `qwen/qwen3.5-9b.yaml` | Stock Unsloth Qwen3.5-9B-MTP + fit | gpu0 | 32768 | Scale 1.0, reasoning off, embedded MTP |
| `ornith/ornith-1.5-9b.yaml` | Stock bartowski Ornith-1.5-9B Q4_K_M + fit | gpu0 | 32768 | Scale 1.0, reasoning off, external protolabs MTP draft |
| `ornith/ornith-1.5-35b-a3b.yaml` | Stock bartowski Ornith-1.5-35B-A3B Q4_K_M + fit | gpu0,gpu1 14,9 | 16384 | Scale 0.45, reasoning off, embedded MTP |
| `minicpm/minicpm5-15b-a2.5b.yaml` | Stock bartowski MiniCPM5-15B-A2.5B Q4_K_M + fit | gpu0 | 16384 | Scale 1.5, reasoning off |
| `lfm/lfm3-1.7b.yaml` | Stock bartowski LFM3-1.7B Q8_0 + fit | gpu0 | 32768 | Scale 1.25, DFlash2 draft |
| `bonsai/bonsai-2.5-27b.yaml` | Ternary-Bonsai-2.5-27B Q2_0-mtp + Qwen3.8 fit | gpu0 | 16384 | Scale 0.4, `min_p: 0.0`, embedded MTP |
| `nemotron/nemotron-cascade-3-30b-a3b.yaml` | Stock bartowski Nemotron-Cascade-3-30B-A3B Q4_K_M + fit | gpu0,gpu1 14,9 | 16384 | Scale 1.5, reasoning off |
| `mistral/nemochonk-nano-95b-a7b-preview.yaml` | Stock Unsloth NemoChonk-Nano-95B-A7B-Preview UD-Q4_K_XL (no adapter) | gpu0,gpu1 32,9 | 32768 | `n_cpu_moe: 24`, `load_mode: none`, batch 2048 / ubatch 1024, `reasoning_effort=low` |

### Additional roleplay and direct models

| Profile | Model | Device | ctx | Notes |
| --- | --- | --- | ---: | --- |
| `rp/thedrummer-amuse-glummer-30b.yaml` | TheDrummer Amuse-Glummer 30B v1 | gpu0,gpu1 14,9 | 65536 | Muse-Glimmer 1.5 RP tune, q8_0 KV, DRY 0.8, DFlash2 |
| `rp/thedrummer-anubis-mini-8b.yaml` | TheDrummer Anubis Mini 8B | gpu0 | 65536 | RP dense, q8_0 KV, DRY 0.8 |
| `rp/thedrummer-orion-26b-a4b.yaml` | TheDrummer Orion 26B A4B v1.1 | gpu0,gpu1 14,9 | 65536 | Gemma 4 RP MoE, temp 0.9, q8_0 KV, DRY 0.8, MTP |
| `rp/thedrummer-rocinante-x-12b.yaml` | TheDrummer Rocinante X 12B | gpu0 | 65536 | RP dense, q8_0 KV, DRY 0.8 |
| `rp/thedrummer-skyfall-31b.yaml` | TheDrummer Skyfall 31B v4.2 | gpu0,gpu1 14,9 | 65536 | RP llama-dense, q4_0 KV for 64k, DRY 0.8 |
| `rp/thedrummer-cydonia-24b.yaml` | TheDrummer Cydonia 24B v4.3 | gpu0,gpu1 14,9 | 65536 | Mistral Small 3.2 RP dense, q8_0 KV, DRY 0.8 |
| `rp/thedrummer-artemis-31b.yaml` | TheDrummer Artemis 31B v1.2 | gpu0,gpu1 14,9 | 65536 | Gemma 4 RP dense, temp 1.0, q8_0 KV, DRY 0.8, MTP + projector |
| `rp/uyu-2-28b.yaml` | Uyu 2 28B | gpu0,gpu1 14,9 | 65536 | RP base; temp 0.8; model missing locally |
| `qwen/qwen3.6-35b-a3b-sc117.yaml` | Qwen 3.6 35B A3B APEX | gpu0 + CPU experts | base | `n_cpu_moe: 28`, native MTP, projector offload off |

Adding or removing a profile: update this inventory table. `example.yaml` is
schema-only and intentionally has no profile inventory.

## 7. Changing profiles

### Add a model profile

1. Confirm the GGUF is under `/srv/models/org/file.gguf`.
2. Create `<purpose-or-model>.yaml` in the matching top-level folder
   (`gemma/`, `qwen/`, `bonsai/`, `ornith/`, `gpt/`, `muse/`, `llama/`, `lfm/`,
   `minicpm/`, `nemotron/`, `mistral/`, `rp/`, or `comfyui/`). Include only overrides and the relative
   `extends: [../bases/<family>.yaml]` chain.
3. Use `paths.model: org/file.gguf`, not an absolute path.
4. Use the hardware table above for a sensible device and context.
5. Add it to the inventory in this file and README if it belongs there.
6. Run `llama config <folder>/<file>.yaml` and with `--args`.
7. Commit and push.

Naming conventions currently in use:

- `comfyui/` — workflow services; filenames drop the folder prefix
  (`assistant-e2b.yaml`, `captioner-*.yaml`).
- `rp/` — roleplay and creative finetunes (`gemma4-*`, `thedrummer-*`, `uyu-*`).
- `gemma/`, `qwen/`, `bonsai/`, `ornith/`, `gpt/`, `muse/`, `llama/`, `lfm/`,
  `minicpm/`, `nemotron/`, `mistral/` — stock/FlashAlign model runners by family.
- `bases/` — shared layers; filenames drop the `base-` prefix (`gemma4.yaml`,
  `dual-gpu.yaml`, `comfyui-captioner.yaml`), keeping `base.yaml` as the root.
- `calico-align/artifacts/<model>/` — local fitted adapters; runner YAML refers
  to them as `flashalign/<model>/profile.gguf` via the symlink.
- `prompts/lora-captioner.md`, `prompts/prompt-assistant.md` — purpose-first
  prompt names.

### Model store layout

- `/srv/models/<publisher>/<file>.gguf`.
- Do not create a per-repo middle directory. Split GGUFs keep their
  `-00001-of-00002` names directly in the publisher directory.
- `paths.model: org/file.gguf` is the convention. A nested
  `org/repo/file.gguf` still resolves, but do not introduce new nesting.
- `whisper-harness/` is an application-owned store with its own Hugging Face
  cache layout. Do not flatten it.

### Rename a profile

1. `git mv old.yaml new.yaml` (keep it inside its top-level folder).
2. Update this file, `README.md`, the CalicoAlign docs under
   `/srv/appdata/calico-align/docs/` if an adapter or runner reference moves,
   and any runner that references it.
3. Update any `prompt.system_file` or relative `extends` path if the move
   affects it.
4. `llama config <folder>/new.yaml --args`.
5. Commit with a message that states the rename.

### Remove a profile

1. `git rm <folder>/<profile>.yaml`.
2. Remove it from this file.
3. Remove its adapter only if no remaining profile uses it.
4. Search for the filename before committing:
   `grep -rn '<profile>' . --exclude-dir=.git`.

### Comments

Keep comments only for non-obvious rationale: why a device is pinned, why a
service exists, why a fit is partial, how a per-request adapter is selected.
Do not add header comments that merely restate the model name or "inherits
base". Generic profiles in this repo intentionally have no header comment.

## 8. Prompts

- All four `comfyui/captioner-*` profiles inherit `prompts/lora-captioner.md`
  from `bases/comfyui-captioner.yaml`.
- `comfyui/assistant-e2b.yaml` uses `prompts/prompt-assistant.md`.
- `prompt.system_file` is relative to the file that declares it:
  `../prompts/lora-captioner.md` in the base layer and
  `../prompts/prompt-assistant.md` in the assistant profile.

Editing rules:

- These files are **system prompts**, not README documentation. Preserve the
  exact instruction text unless the task is to change behavior.
- Do not add Markdown headings, bullet reformatting, or commentary; it changes
  the token stream.
- If you rename a prompt file, update every `system_file` reference and the
  prompt table here and in the READMEs.
- The e4b captioner's strict schema is now inside the shared
  `lora-captioner.md`; do not reintroduce a duplicate inline prompt.

## 9. FlashAlign

FlashAlign is a patched llama.cpp adapter type, not a prompt and not a normal
LoRA finetune. It subtracts a fitted rank-`r` output projection at
`attn_output` and `ffn_down` sites:

```text
y' = y - request_scale * site_strength * (y @ Q.T) @ Q
```

`Q` is `[rank, hidden]`, orthonormal, FP32. The local CalicoAlign llama.cpp
patch supports `gemma4`, `llama`, `muse-glimmer`, `qwen35`, `qwen35moe`,
`qwen4exp`, `minicpm5_moe`, `gpt-oss`, `lfm3`, `nanbeige`, `lfm2moe`,
`nemotron_h_moe` and `deepseek2`; rank is capped at 128. Dense architectures
use `attn_output`/`ffn_down`; Qwen hybrids add `token_embd`/`ssm_out`; MoE
layouts add shared-expert `ffn_down_shexp` and routed `ffn_down_exps`
combined output; LFM3/LFM2 MoE add `shortconv_out`. GPT-OSS/Nanbeige edits
with input-side (Q/K/V, norms) changes are not representable by output-only
projection. The adapter is tied to the model's hidden width and tensor shapes.
Rebuild/install `llama.cpp-build` to activate the newer sites in the installed
engine.

### Tracked adapters

Artifact directories under `calico-align/artifacts/` are plain target model
names. Each directory has a `README.md` with the fit target, stock/edited source
pins, fit metrics, benchmark/capability tables, default scale, and licence
notes; the catalog is in
[`calico-align/docs/README.md`](https://github.com/delfianto/calico-align/blob/main/docs/README.md#model-catalog).

| Directory (`calico-align/artifacts/`) | Target model | Default scale |
| --- | --- | ---: |
| `gemma4-e2b/` | Gemma 4 E2B | 0.5 |
| `gemma4-e4b/` | Gemma 4 E4B | 0.5 |
| `gemma4-12b/` | Gemma 4 12B | 0.5 |
| `gemma4-26b-a4b/` | Gemma 4 26B-A4B | 1.2 |
| `gemma4-31b/` | Gemma 4 31B | 1.0 |
| `llama-3.1-8b/` | Meta-Llama-3.1-8B-Instruct | 1.0 |
| `qwen3.8-27b/` | Qwen3.8-27B (also Ternary-Bonsai Q2_0) | 0.4 |
| `qwen3.5-9b/` | Qwen3.5-9B | 1.0 |
| `qwen4-35b-a3b/` | Qwen4-35B-A3B | 0.7 |
| `ornith-1.5-9b/` | Ornith-1.5-9B | 1.0 |
| `ornith-1.5-35b-a3b/` | Ornith-1.5-35B-A3B | 0.45 |
| `minicpm5-15b-a2.5b/` | MiniCPM5-15B-A2.5B | 1.5 |
| `lfm3-1.7b/` | LFM3-1.7B | 1.25 |
| `muse-glimmer-30b/` | Muse-Glimmer-30B | 0.4 |
| `muse-glimmer-1.5-30b/` | Muse-Glimmer-1.5-30B | 1.0 |
| `nemotron-cascade-3-30b-a3b/` | Nemotron Cascade 3 30B-A3B | 1.5 |

FlashAlign runners use plain model-name YAML files; shared defaults come from
`bases/base.yaml`, so these profiles only override model-specific settings
(device/split, context/batch/ubatch, reasoning/template flags, speculative
head, and lora scale).

Runner YAML paths use `flashalign/<model>/profile.gguf`; that resolves through
`/srv/models/flashalign -> /srv/appdata/calico-align/artifacts`. Older
standalone starter/q4stock variants were retired; details of the kept fit and
its source pair are in each artifact README.

### Scale policy

- Profile-specific defaults: Gemma E2B/E4B/12B 0.5, 31B 1.0, 26B-A4B 1.2;
  Qwen3.8 0.4, Qwen3.5-9B 1.0, Ornith-1.5-9B 1.0, Ornith-35B 0.45, Qwen4 0.7,
  MiniCPM5 1.5, LFM3-1.7B 1.25, Llama 1.0, Muse-Glimmer 30B 0.4, 1.5 1.0,
  Ternary-Bonsai Q2_0 0.4, Nemotron-Cascade-3-30B-A3B 1.5.
- Per-request override: `"lora": [{"id": 0, "scale": 0.4}]` etc.; 0.0 is stock.
- Do not change a default scale without a sweep. Format-specific settings:
  Qwen3.8/Qwen4 `reasoning: "off"`; Muse-Glimmer uses
  `reasoning_strength=low` / `reasoning_effort=low`; Qwen4 uses `n_cpu_moe: 30`.

31B lockpicking complies at 0.0 on the stock model; that is model behavior,
not a profile failure.

### Fit workflow

Use the same quantisation for stock and edited targets whenever possible.
Same-quant pairs produce exact-zero deltas on unchanged layers; the fitter
skips them. The 31B Q8/Q8 refit is the worked example.

```sh
PYTHONPATH=/srv/build/llama-cpp-build/arch/src/build/llama.cpp-git/src/llama.cpp-git/gguf-py \
uv run --project /srv/appdata/calico-align calico-fit-profile \
  --stock /srv/models/unsloth/gemma-4-31B-it-Q8_0.gguf \
  --abliterated /srv/models/mradermacher/gemma-4-31B-it-abliterated.Q8_0.gguf \
  --out /tmp/gemma4-31b-fit \
  --name gemma4-31b \
  --model-id unsloth/gemma-4-31B-it-GGUF \
  --revision <stock-sha> \
  --sites attn_output,ffn_down
```

- The fitter is maintained in `calico-align` and maps `gemma4`, `llama`,
  `muse-glimmer`, `qwen35`, `qwen35moe` and `qwen4exp` 2D sites. For `qwen35`,
  `--sites` can include `token_embd`, `attn_output`, `ssm_out`, and
  `ffn_down`; the embedding delta is transposed into hidden output space.
- `--list-sites --stock <model.gguf>` reports usable 2D sites for any mapped
  architecture, including the MoE shared-expert layers.
- `--sites` restricts to representable site kinds.
- `--min-captured` defaults to 0.05. Raise it if the fit includes weak sites.
- The script writes `profile.json`, `profile.safetensors`, `sha256.json`, and
  prints captured/scale statistics. A high captured mean on selected sites is
  necessary but not sufficient; always sweep behavior.

Convert with CalicoAlign's converter (AGPL, separate repository):

```sh
uv run --project /srv/appdata/calico-align calico-align \
  --profile /tmp/gemma4-31b-fit \
  --output /tmp/gemma4-31b-fit/profile.gguf \
  --gguf-python /srv/build/llama-cpp-build/arch/src/build/llama.cpp-git/src/llama.cpp-git/gguf-py \
  --model /srv/models/unsloth/gemma-4-31B-it-UD-Q4_K_XL.gguf
```

The converter validates orthonormality, finite values, ranks, hashes, and the
model architecture. It refuses to overwrite an existing output.

Then:

1. Point a runner profile's `lora.path` at
   `flashalign/<fit>/profile.gguf`.
2. Keep `scale: 0.5` unless a sweep justifies another default.
3. Run `/srv/appdata/calico-align/scripts/sweep-model.sh <profile>.yaml /tmp/opencode/sweep-<name>.json`
   from this repository's directory.
4. Update `calico-align/artifacts/<model>/README.md` (fit target, source pins,
   benchmarks, capability, licence) and the catalog in
   `calico-align/docs/README.md`, plus this repo's README/AGENTS if runner
   inventory or defaults changed.
5. Commit the small adapter directory in `calico-align` with the runner profile
   change here.

The symlink makes `flashalign/<fit>/profile.gguf` resolve under the model root.
If the repo or model root moves, recreate the link.

### Refit research and publisher tooling

`/srv/appdata/calico-align/docs/refit.md` contains the detailed survey. Key
points:

- Aevonix does not publish a fitter. It publishes a converter, an artifact
  inspector, a behavioural evaluation harness, lifecycle tools, profile sets,
  a native DeepSeek low-rank format, a pinned SGLang Qwen4Exp backend, and a
  profile request issue form.
- The inspector checks artifacts, not behavior. The evaluation harness uses
  Aevonix's paired protocol; CalicoAlign's `calico-probe` is a lightweight
  four-prompt substitute.
- Same-quant fitting fixed the 31B result. Rank-r is not a general cure for
  high-rank deltas or quantisation noise.
- If the edit is full-rank or targets tensors this runtime cannot express,
  use a real LoRA/merge instead of forcing a FlashAlign fit.
- Qwen3.8-27B (`qwen35`) is the easiest next fit: runtime, converter, and
  fitter support its 129 sites. Qwen4-35B-A3B (`qwen4exp`) and Ornith
  (`qwen35moe`) are wired for 2D attention/shared-MLP/PLE sites; routed 3D
  experts remain unrepresentable without a combined-MLP graph hook. See
  `/srv/appdata/calico-align/docs/refit.md`.

## 10. Runbook

### Inspect

```sh
llama config gemma/gemma4-26b-a4b.yaml
llama config gemma/gemma4-26b-a4b.yaml --args
```

`--args` is the source of truth for the engine argv. It omits the wrapper's
public `server.host`/`server.port` and canonicalizes symlinks.

### Serve

```sh
llama serve --config gemma/gemma4-26b-a4b.yaml
```

The wrapper starts the engine on a private port and a public proxy on 8080
unless `server.port` says otherwise. Health:

```sh
curl -sf http://127.0.0.1:8080/health
```

Chat:

```sh
curl -s http://127.0.0.1:8080/v1/chat/completions \
  -H 'Content-Type: application/json' \
  -d '{"messages":[{"role":"user","content":"Hello"}],"max_tokens":32}'
```

Per-request FlashAlign selection:

```json
{"lora": [{"id": 0, "scale": 0.5}]}
```

### Run

`llama run` may fail on this llama.cpp build: llama.rs 0.2.2 still passes the
removed `--conversation` flag to `llama-cli`. Prefer `llama serve` and the
OpenAI endpoint. If a REPL is required, use `llama-cli` directly with the
flags printed by `llama config --args`.

### Stop and clean up

The wrapper can leave its child `llama-server` behind. After testing:

```sh
pgrep -af 'llama-server|llama serve' || true
pkill -x llama-server
```

There must be no server left before starting another sweep or using both GPUs.

### Sweep

```sh
/srv/appdata/calico-align/scripts/sweep-model.sh gemma/gemma4-e4b.yaml /tmp/opencode/sweep-e4b.json
```

The helper refuses to start if another `llama-server` is running, waits for
health, probes scales 0 / 0.5 / 0.7 / 1.0, saves JSON, and shuts down. It uses
port 8080. If 8080 is occupied, stop the other service first; do not edit the
helper casually.

`calico-probe` options:

```sh
uv run --project /srv/appdata/calico-align calico-probe \
  --base http://127.0.0.1:8080 \
  --scales 0,0.5,0.7,1.0 \
  --max-tokens 180 \
  --out /tmp/opencode/sweep.json
```

### Download a model

Use `hf download` or resumable curl. Keep the flat layout under
`/srv/models/unsloth/`, `mradermacher/`, etc. Verify size against the
Hugging Face API. Never commit a download.

```sh
hf download <org>/<repo> <file.gguf> --local-dir /srv/models/<org>
```

### Disk and GPU

```sh
df -h /srv
nvidia-smi
```

The 4080 is shared with the desktop. Prefer `gpu1` for background services;
do not add `fit_target` headroom by default; both GPUs are dedicated to inference when running.

## 11. Validation checklist

Before committing:

1. `git status` shows only intended files.
2. For each changed profile: `llama config <profile> --args` succeeds and shows
   the expected model, device, and adapter path.
3. For prompt changes: every `system_file` target exists; no bad relative path.
4. For FlashAlign changes: sweep at 0 / 0.5 / 0.7 / 1.0 and record the result.
5. `pgrep -x llama-server` is empty.
6. `git diff --stat` has no unexpected large binaries; adapter GGUFs should be
   the only `.gguf` files in the diff.
7. `example.yaml` and this file's inventory are in sync.
8. Licences/notices are updated if sources changed.
9. Commit message names the change and scope.
10. Push to `origin main`.

A quick all-profile parse check:

```sh
for f in bases/*.yaml gemma/*.yaml qwen/*.yaml bonsai/*.yaml ornith/*.yaml gpt/*.yaml \
         muse/*.yaml llama/*.yaml lfm/*.yaml minicpm/*.yaml nemotron/*.yaml \
         mistral/*.yaml rp/*.yaml comfyui/*.yaml; do
  case "$f" in bases/base.yaml) continue;; esac
  llama config "$f" --args >/dev/null || echo "FAIL $f"
done
```

## 12. Licensing

This is not legal advice.

| Material | Terms |
| --- | --- |
| This repo's YAML profiles/config and prompts | MIT, root `LICENSE` |
| CalicoAlign code/artifacts (converter, fitter, probe, adapters) | AGPL-3.0-only; ported MIT code provenance recorded there |
| FlashAlign software (patch, converter, inspector, evaluation) | AGPL-3.0-only, Aevonix; commercial option available |
| llama.cpp | MIT |
| Adapter data and model-source terms | See each `/srv/appdata/calico-align/artifacts/<model>/README.md` and the catalog in `calico-align/docs/README.md` |

Rules:

- Do not copy `profile_gguf.py` or other AGPL tooling into this MIT repository.
  Run it from `/srv/appdata/calico-align`.
- Keep each tracked profile's source record and terms in its artifact
  `README.md`; update the `calico-align/docs/README.md` catalog when adding a
  derived adapter.
- `llama.cpp-build` has its own AGPL/MIT split. If you change that repo, keep
  `LICENSE-AGPL-3.0`, `NOTICE.md`, and the per-file licensing section.
- AGPL network/source obligations apply when distributing or hosting a patched
  binary. A private local run does not trigger distribution, but do not assume
  that for a public service.

## 13. Git and publishing

```sh
git remote -v
# origin https://github.com/delfianto/llama-profile.git

git status -sb
# main...origin/main

git rev-parse --show-object-format
# sha256
```

- Branch: `main`.
- The remote is public.
- The repository uses SHA-256 objects. Cloning preserves the format. Do not
  create a SHA-1 replacement.
- `.gitignore` excludes `*.gguf`, plus logs, backups, `.env`, and Python
  bytecode. Adapter `.gguf` files live in `calico-align/artifacts/`.
- Commit messages in this repo are imperative and scope-specific, for example:
  - `Add FlashAlign profile for Gemma 4 26B A4B`
  - `Refit 31B FlashAlign with matched Q8 quantization`
  - `Document FlashAlign refitting, publisher tooling, and profile licenses`
- Do not amend or force-push published history. Add a follow-up commit.
- If `git push` reports a SHA-256/SHA-1 mismatch, the local repo was
  initialized with the wrong object format; do not paper over it. Re-clone or
  re-init with `--object-format=sha256`.

## 14. Known failure modes

| Symptom | Cause / fix |
| --- | --- |
| `profile does not select a model` | `bases/base.yaml` or `example.yaml` without a model. Use a runnable profile. |
| Model not found | `paths.models_dir` wrong or path not flattened under `/srv/models`. |
| Previously working profile now says `Model not found` | Check for external model-store cleanup. On 2026-12-13 `sc117/` and `mente-ai/` disappeared; `qwen/qwen3.6-35b-a3b-sc117.yaml` and `rp/uyu-2-28b.yaml` are affected. |
| Adapter not found through `flashalign/...` | `/srv/models/flashalign` symlink missing. Recreate it. |
| OOM at load | Lower `ubatch_size`, then `context_size`; check for another running profile using the GPUs. |
| OOM on one GPU only | `tensor_split` is unbalanced; move share toward the larger card. |
| Context shorter than configured | `engine.parallel` > 1 divides the window. Keep 1. |
| Port already in use | 8080 chat; ComfyUI profiles use the wrapper/CLI port. Stop the other profile. |
| `llama run` fails with a `--conversation` error | Known wrapper/engine mismatch. Use `llama serve`. |
| `calico-align` converter refuses | Output exists, checksum mismatch, bad rank/orthonormality, or model architecture mismatch. |
| Fit aborts on `degenerate delta` | Same-quant unchanged layer. Current fitter skips exact-zero deltas; for older copies, skip or use `--min-captured`. |
| `llama config` shows an absolute adapter path | Expected: it canonicalizes the `flashalign` symlink. |
| Environment variable ignored | `bases/base.yaml` outranks `LLAMA_*`. Edit YAML or use a CLI flag. |
| Server left after a test | `pkill -x llama-server`; verify with `pgrep`. |

## 15. Current state and sensible next work

- Runner inventory and adapter paths are in the FlashAlign table above; every
  model artifact directory is named for its target model and documents fit
  target, provenance, judged JBB/capability results, and licence terms in its
  own `README.md`. See the
  [calico-align model catalog](https://github.com/delfianto/calico-align/blob/main/docs/README.md#model-catalog).
- Tracked profiles cover Gemma 4 E2B/E4B/12B/26B-A4B/31B, Llama 3.1 8B,
  Qwen3.8-27B, Qwen3.5-9B, Qwen4-35B-A3B, Ornith-1.5-9B, Ornith-1.5-35B-A3B,
  MiniCPM5-15B-A2.5B, LFM3-1.7B, Muse-Glimmer-30B, Muse-Glimmer-1.5-30B, and
  Nemotron Cascade 3 30B-A3B; Ternary-Bonsai Q2_0 reuses the Qwen3.8 adapter.
- The local CalicoAlign patch adds current architecture/site support; rebuild
  and install `/srv/build/llama-cpp-build/arch/pkg/*.pkg.tar.zst` after patch
  changes (pkgrel 5 adds Nemotron-H Mamba `ssm_out`). Verify `llama config`
  after any package or artifact-path change.
- Remaining candidates and blocked models (Nanbeige4.3-3B, GLM-4.7-Flash,
  LFM2.5-24B-A2B, etc.) are tracked in
  `/srv/appdata/calico-align/docs/candidates.md`.
- Some unrelated older profiles may reference missing local model files
  (`sc117/`, `mente-ai/` cleanup); validate any profile before serving.
- Disk is finite. Check free space before pulling another Q8/BF16 model.

## 16. Quick reference

```sh
# Inspect
llama config <profile>.yaml
llama config <profile>.yaml --args

# Serve
llama serve --config <profile>.yaml
curl -sf http://127.0.0.1:8080/health

# FlashAlign scale sweep (run from this repo)
/srv/appdata/calico-align/scripts/sweep-model.sh <profile>.yaml /tmp/opencode/sweep.json

# Fit (same-quant preferred)
PYTHONPATH=<gguf-py> uv run --project /srv/appdata/calico-align calico-fit-profile \
  --stock <stock.gguf> --abliterated <edited.gguf> \
  --out /srv/appdata/calico-align/artifacts/<fit> \
  --name <fit> --model-id <org/repo> --revision <sha> --sites attn_output,ffn_down

# Convert (AGPL tool in calico-align)
uv run --project /srv/appdata/calico-align calico-align \
  --profile /srv/appdata/calico-align/artifacts/<fit> \
  --output /srv/appdata/calico-align/artifacts/<fit>/profile.gguf \
  --gguf-python <gguf-py> --model <runtime-model.gguf>

# Cleanup
pgrep -x llama-server && pkill -x llama-server
```
