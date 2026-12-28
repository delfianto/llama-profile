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
   model weights need a source record and the applicable model terms. See
   `/srv/appdata/calico-align/docs/profile-notices.md`.
6. **Use `git mv` for renames** and update every reference: `example.yaml`,
   `AGENTS.md`, `README.md`, the relevant runner profile, any system prompt
   path, and the CalicoAlign docs under `/srv/appdata/calico-align/docs/` when
   an adapter or fitter changes.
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
| Vision services | `127.0.0.1:8091` |
| ComfyUI prompt service | `127.0.0.1:8093` |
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
base.yaml                         machine defaults (paths, compute, engine, sampling)
<model>.yaml                      one runnable profile per model/service
example.yaml                      commented schema; `extends: []`, not runnable
prompts/
  lora-captioner.md               shared LoRA dataset caption prompt
  prompt-assistant.md             ComfyUI prompt-assistant prompt
LICENSE                           MIT for this repository's code
README.md                         user-facing technical reference
```

The companion `/srv/appdata/calico-align` repository holds the FlashAlign code
and artifacts previously stored in `flashalign/`: `artifacts/` (adapter bundles),
`src/calico_align/` (converter/fitter/probe/synthetic/scale tooling), `scripts/`
(sweep helper), `docs/` (profiles, refit, notices), and its own `licenses/`.

`example.yaml` lists the active profiles. Keep that list in sync when adding or
removing a profile. The README intentionally does not contain a per-profile
catalog; this file does.

## 5. How a profile works

Precedence, low to high:

1. Built-in defaults.
2. Environment variables (`LLAMA_*`).
3. `base.yaml` discovered beside the profile, `--base FILE`, or `extends:`.
4. The model profile.
5. Positional model and CLI `--device`.

Important consequences:

- **YAML beats the environment.** `LLAMA_CTX_SIZE=8192` does not override
  `inference.context_size` in `base.yaml`. Edit the YAML or use a supported CLI
  flag.
- `llama serve --config profile.yaml` automatically layers the sibling
  `base.yaml`. `--no-base` disables it.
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

The machine layer is `base.yaml`: `gpu0`, 999 GPU layers, flash attention,
`mmap+mlock`, 32k context, 2048 batch, 16 threads, q4_0 KV, jinja, parallel 1,
temperature 0.7 / top_k 40 / top_p 0.95 / min_p 0.05.

## 6. Profile inventory

Devices `gpu0` / `gpu1` map to `CUDA0` / `CUDA1`. `ctx` is the profile's
override; `base` means it inherits 32768.

### ComfyUI services

| Profile | Model | Device | Port | Purpose |
| --- | --- | --- | ---: | --- |
| `comfyui-assistant.yaml` | Gemma 4 E2B Aggressive Q4_K_P | gpu1 | 8093 | Prompt assistant; `prompts/prompt-assistant.md` |
| `comfyui-captioner-e2b.yaml` | Gemma 4 E2B Aggressive + f16 projector | gpu1 | 8091 | Captioner; `prompts/lora-captioner.md` |
| `comfyui-captioner-e4b.yaml` | Gemma 4 E4B Aggressive + f16 projector | gpu1 | 8091 | Captioner; `prompts/lora-captioner.md` |
| `comfyui-captioner-12b.yaml` | Gemma 4 12B Balanced + BF16 projector | gpu1 | 8091 | Captioner; `prompts/lora-captioner.md` |
| `comfyui-captioner-26b-a4b.yaml` | Gemma 4 26B A4B Balanced + BF16 projector | gpu1 | 8091 | Captioner; `prompts/lora-captioner.md` |

Only one captioner can bind 8091 at a time. Only one service can bind 8093 at
a time.

### Gemma 4 chat and FlashAlign

| Profile | Model | Device | ctx | Notes |
| --- | --- | --- | ---: | --- |
| `gemma4-e2b-aggressive.yaml` | Gemma 4 E2B Aggressive Q4_K_P | gpu0 | base | Plain chat |
| `gemma4-12b-balanced-mtp.yaml` | Gemma 4 12B Balanced + MTP | gpu0 | 8192 | MTP, `draft_max: 1` |
| `gemma4-26b-a4b-balanced-mtp.yaml` | Gemma 4 26B A4B Balanced + MTP | gpu0,gpu1 14,9 | 16384 | MTP, fit 768 |
| `gemma4-irrlicht-untied-26b-a4b.yaml` | Gemma 4 Irrlicht Untied 26B A4B | gpu0,gpu1 14,9 | base | RP MoE, temp 1.0, q8_0 KV, DRY 0.8 |
| `gemma4-lunelight-31b.yaml` | G4 LuneLight v1.1 31B | gpu0,gpu1 14,9 | base | RP dense, temp 0.95, q8_0 KV, DRY 0.8 |
| `gemma4-meromero-26b-a4b.yaml` | G4 MeroMero 26B A4B | gpu0,gpu1 14,9 | base | RP MoE, temp 0.95, q8_0 KV, DRY 0.8 |
| `gemma4-meromero-31b.yaml` | G4 MeroMero v2 31B | gpu0,gpu1 14,9 | base | RP dense, temp 0.9, q8_0 KV, DRY 0.8 |
| `gemma4-e2b-flashalign.yaml` | Stock Unsloth E2B + fitted adapter | gpu0 | 16384 | Default scale 0.5 |
| `gemma4-e2b-flashalign-synthetic.yaml` | Stock Unsloth E2B + synthetic fixture | gpu0 | 8192 | Scale 0.0, smoke test |
| `gemma4-e4b-flashalign.yaml` | Stock Unsloth E4B + local fit | gpu0 | 16384 | Scale 0.5 |
| `gemma4-12b-flashalign.yaml` | Stock Unsloth 12B + local fit | gpu0 | 16384 | Scale 0.5 |
| `gemma4-26b-a4b-flashalign.yaml` | Stock Unsloth 26B A4B + Trevor EGA fit | gpu0,gpu1 14,9 | 16384 | Scale 1.2, 90 sites incl. routed experts |
| `gemma4-31b-flashalign.yaml` | Stock Unsloth 31B + Q8/Q8 fit | gpu0,gpu1 14,9 | 16384 | Scale 1.0 |
| `qwen3.8-27b-flashalign.yaml` | Stock Unsloth Qwen3.8-27B + fit | gpu0,gpu1 14,9 | 16384 | Scale 0.4, reasoning off |
| `qwen4-35b-a3b-flashalign.yaml` | Stock Unsloth Qwen4-35B-A3B + fit | gpu0,gpu1 14,9 | 16384 | Scale 0.7, `n_cpu_moe: 30`, reasoning off |
| `llama-3.1-8b-flashalign.yaml` | Stock bartowski Llama 3.1 8B Q8_0 + fit | gpu0 | 32768 | Scale 1.0 |
| `muse-glimmer-30b-flashalign.yaml` | Stock Unsloth Muse-Glimmer-30B + fit | gpu0,gpu1 14,9 | 16384 | Scale 0.4, `reasoning_strength=low` |
| `muse-glimmer-1.5-30b-flashalign.yaml` | Stock Unsloth Muse-Glimmer-1.5-30B + fit | gpu0,gpu1 14,9 | 16384 | Scale 1.0, `reasoning_effort=low` |
| `qwen3.5-9b-flashalign.yaml` | Stock mradermacher Qwen3.5-9B + fit | gpu0 | 16384 | Scale 1.0, reasoning off |
| `ornith-1.5-9b-flashalign.yaml` | Stock mradermacher Ornith-1.5-9B + fit | gpu0 | 16384 | Scale 1.0, reasoning off |
| `ornith-1.5-35b-a3b-flashalign.yaml` | Stock mradermacher Ornith-1.5-35B-A3B + fit | gpu0,gpu1 14,9 | 16384 | Scale 0.45, reasoning off |
| `minicpm5-15b-a2.5b-flashalign.yaml` | Stock mradermacher MiniCPM5-15B-A2.5B + fit | gpu0 | 16384 | Scale 1.5, reasoning off |
| `lfm3-1.7b-flashalign.yaml` | Stock LiquidAI LFM3-1.7B Q8_0 + fit | gpu0 | 32768 | Scale 1.25 |
| `bonsai-2.5-27b-flashalign.yaml` | Ternary-Bonsai-2.5-27B Q2_0 + Qwen3.8 fit | gpu0 | 16384 | Scale 0.4, `min_p: 0.0` |
| `nemotron-cascade-3-30b-a3b-flashalign.yaml` | Stock mradermacher Nemotron-Cascade-3-30B-A3B IQ4_XS + fit | gpu0,gpu1 14,9 | 16384 | Scale 1.5, reasoning off |

### Other chat profiles

| Profile | Model | Device | ctx | Notes |
| --- | --- | --- | ---: | --- |
| `thedrummer-anubis-mini-8b.yaml` | TheDrummer Anubis Mini 8B | gpu0 | base | Base sampling |
| `thedrummer-orion-26b-a4b.yaml` | TheDrummer Orion 26B A4B v1 | gpu0,gpu1 14,9 | base | Gemma 4 RP MoE, temp 0.9, q8_0 KV, DRY 0.8 |
| `thedrummer-rocinante-x-12b.yaml` | TheDrummer Rocinante X 12B | gpu0 | 16384 | Base sampling |
| `thedrummer-skyfall-31b.yaml` | TheDrummer Skyfall 31B v4.2 | gpu0,gpu1 11,10 | 16384 | fit 1024 |
| `uyu-2-28b.yaml` | Uyu 2 28B | gpu0,gpu1 14,9 | 4096 | temp 0.8 |
| `qwen3.6-35b-a3b-apex-quality.yaml` | Qwen 3.6 35B A3B APEX | gpu0 + CPU experts | base | `n_cpu_moe: 28`, native MTP, projector offload off |
| `qwen3.8-27b-aggressive.yaml` | Qwen 3.8 27B Aggressive | gpu0,gpu1 11,10 | base | MTP, fit 1536, temp 1.0 |

Adding or removing a profile: update `example.yaml` and this inventory table.

## 7. Changing profiles

### Add a model profile

1. Confirm the GGUF is under `/srv/models/org/file.gguf`.
2. Create `<purpose-or-model>.yaml` in the repo root. Include only overrides.
3. Use `paths.model: org/file.gguf`, not an absolute path.
4. Use the hardware table above for a sensible device and context.
5. Add it to the active list in `example.yaml`.
6. Add it to the inventory in this file.
7. Run `llama config <file>` and `llama config <file> --args`.
8. Commit and push.

Naming conventions currently in use:

- `comfyui-*` — services driven by the ComfyUI workflow.
- `thedrummer-*` — TheDrummer finetunes.
- `gemma4-*` — Gemma 4 chat and FlashAlign runners.
- `qwen*` — Qwen runners.
- `calico-align/artifacts/gemma4-*-fit/` — local fitted adapters; runner YAML
  still refers to them as `flashalign/gemma4-*-fit/profile.gguf` via the symlink.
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

1. `git mv old.yaml new.yaml`.
2. Update `example.yaml`, this file, `README.md`, the CalicoAlign docs under
   `/srv/appdata/calico-align/docs/` if an adapter or fitter reference moves,
   and any runner that references it.
3. Update any `prompt.system_file` or `lora.path` if the move affects a
   relative path.
4. `llama config new.yaml --args`.
5. Commit with a message that states the rename.

### Remove a profile

1. `git rm <profile>.yaml`.
2. Remove it from `example.yaml` and this file.
3. Remove its adapter only if no remaining profile uses it.
4. Search for the filename before committing:
   `grep -rn '<profile>' . --exclude-dir=.git`.

### Comments

Keep comments only for non-obvious rationale: why a device is pinned, why a
service exists, why a fit is partial, how a per-request adapter is selected.
Do not add header comments that merely restate the model name or "inherits
base". Generic profiles in this repo intentionally have no header comment.

## 8. Prompts

- All four `comfyui-captioner-*` profiles use `prompts/lora-captioner.md`.
- `comfyui-assistant.yaml` uses `prompts/prompt-assistant.md`.
- `prompt.system_file` is relative to the declaring profile (repo root), so
  these paths are `prompts/...`.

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

| Directory | Model | Hidden | Sites | Captured mean | Default |
| --- | --- | ---: | ---: | ---: | ---: |
| `calico-align/artifacts/gemma4-e2b/` | Stock Unsloth E2B | 1536 | 48 (24×2) | high, fitted E2B | 0.5 |
| `calico-align/artifacts/gemma4-e2b-synthetic/` | Fixture | 1536 | all E2B sites | n/a | 0.0 |
| `calico-align/artifacts/gemma4-e4b-abliterated-fit/` | Stock Unsloth E4B | 2560 | 34 (17×2) | 0.081 | 0.5 |
| `calico-align/artifacts/gemma4-12b-abliterated-fit/` | Stock Unsloth 12B | 3840 | 12 (6×2) | 0.025 | 0.5 |
| `calico-align/artifacts/gemma4-26b-a4b-v1/` | Stock Unsloth 26B-A4B | 2816 | 50 (25×2) | Aevonix starter reference | - |
| `calico-align/artifacts/gemma4-26b-a4b-trevor-fit/` | Stock Unsloth 26B-A4B | 2816 | 90 (30×3) | 0.911 | 1.2 |
| `calico-align/artifacts/gemma4-31b-samequant-fit/` | Stock Unsloth 31B | 5376 | 58 (29×2) | 0.809 | 1.0 |
| `calico-align/artifacts/qwen35-27b-abliterated-fit/` | Stock Unsloth Qwen3.8-27B | 5120 | 62 | 0.177 | 0.4 |
| `calico-align/artifacts/qwen4exp-35b-a3b-abliterated-fit/` | Stock Unsloth Qwen4-35B-A3B | 2048 | 78 | 0.479 | 0.7 |
| `calico-align/artifacts/llama-3.1-8b-abliterated-fit/` | Stock bartowski Llama 3.1 8B | 4096 | 64 | 0.848 | 1.0 |
| `calico-align/artifacts/muse-glimmer-30b-abliterated-fit/` | Stock mradermacher Muse-Glimmer-30B | 6656 | 98 | 0.118 | 0.4 |
| `calico-align/artifacts/muse-glimmer-1.5-30b-abliterated-fit/` | Stock Unsloth Muse-Glimmer-1.5-30B | 6656 | 13 | 0.665 | 1.0 |
| `calico-align/artifacts/qwen35-9b-abliterated-fit/` | Stock mradermacher Qwen3.5-9B | 4096 | 62 | 0.229 | 1.0 |
| `calico-align/artifacts/qwen35-ornith-1.5-9b-abliterated-fit/` | Stock mradermacher Ornith-1.5-9B | 4096 | 42 | 0.902 | 1.0 |
| `calico-align/artifacts/qwen35moe-ornith-1.5-35b-a3b-abliterated-fit/` | Stock mradermacher Ornith-1.5-35B-A3B | 4096 | 67 | 0.122 | 0.45 |
| `calico-align/artifacts/minicpm5-15b-a2.5b-abliterated-fit/` | Stock mradermacher MiniCPM5-15B-A2.5B | 4096 | 24 | 0.109 | 1.5 |
| `calico-align/artifacts/lfm3-1.7b-abliterated-fit/` | Stock LiquidAI LFM3-1.7B | 2048 | 43 | 0.937 | 1.25 |
| `calico-align/artifacts/nemotron-cascade-3-30b-a3b-heretic-fit/` | Stock mradermacher Nemotron-Cascade-3-30B-A3B | 2688 | 61 | 0.087 | 1.5 |

Runner YAML paths still use `flashalign/<name>/profile.gguf`; that resolves
through `/srv/models/flashalign -> /srv/appdata/calico-align/artifacts`.

Selected sites are intentional:

- E4B source edits 17 of 42 layers, `o_proj` + `down_proj`; the fit wrote
  exactly 17 layers × 2.
- 12B source edits only layers 23-28; the fit wrote exactly 6 layers × 2.
  The low global mean is diluted by the 42 unmodified layers.
- 31B source edits Q/K/V/O; Q/K/V cannot be represented here. The initial
  Q4/Q8 fit was noisy. A Q8-vs-Q8 refit skipped unchanged sites and found
  29 layers × 2 at 0.809. Attention-only was clean but behaviorally weak;
  adding the MLP sites restored behavior. It is an approximation, not exact
  checkpoint equivalence.
- 26B-A4B is MoE: the Trevor EGA Q8/Q8 fit covers all 30 layers of attention,
  shared MLP, and combined routed-expert `ffn_down_exps` (90 sites, 0.911 mean
  captured). The older Aevonix starter (50 sites) is reference only.
- Non-Gemma fits and judged JBB n=20 / capability results are in
  `calico-align/docs/family/`: Qwen3.8 0.4, Qwen3.5-9B 1.0, Ornith-1.5-9B 1.0,
  Ornith-1.5-35B-A3B 0.45, Qwen4 0.7, MiniCPM5-15B 1.5, LFM3-1.7B 1.25,
  Llama 1.0, Muse-Glimmer-30B 0.4, Muse-Glimmer-1.5-30B 1.0, Ternary-Bonsai
  Q2_0 0.4 (reuses Qwen3.8 adapter), Nemotron-Cascade-3-30B-A3B 1.5.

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
  --out /srv/appdata/calico-align/artifacts/gemma4-31b-example-fit \
  --name gemma4-31b-example-fit \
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
  --profile /srv/appdata/calico-align/artifacts/gemma4-31b-example-fit \
  --output /srv/appdata/calico-align/artifacts/gemma4-31b-example-fit/profile.gguf \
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
4. Update `calico-align/docs/profiles.md`, `docs/refit.md`,
   `docs/profile-notices.md`, and this repo's README with the fit numbers,
   sources, and licences.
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
llama config gemma4-26b-a4b-flashalign.yaml
llama config gemma4-26b-a4b-flashalign.yaml --args
```

`--args` is the source of truth for the engine argv. It omits the wrapper's
public `server.host`/`server.port` and canonicalizes symlinks.

### Serve

```sh
llama serve --config gemma4-26b-a4b-flashalign.yaml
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
/srv/appdata/calico-align/scripts/sweep-model.sh gemma4-e4b-flashalign.yaml /tmp/opencode/sweep-e4b.json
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
keep a `fit_target` margin when using both cards.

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
for f in *.yaml; do
  case "$f" in base.yaml|example.yaml) continue;; esac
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
| Aevonix 26B-A4B starter profile | Apache-2.0; its `LICENSE` is in `calico-align/artifacts/gemma4-26b-a4b-v1/LICENSE` |
| Unsloth Gemma 4 stock GGUFs | Apache-2.0 |
| E2B/E4B edited checkpoints | cards declare `gemma` |
| 12B/31B edited checkpoints | Apache-2.0 |
| Adapter data and licence text | See `/srv/appdata/calico-align/docs/profile-notices.md` |

Rules:

- Do not copy `profile_gguf.py` or other AGPL tooling into this MIT repository.
  Run it from `/srv/appdata/calico-align`.
- Keep each tracked profile's source record and terms.
  `calico-align/docs/profile-notices.md` is the per-profile map; update it when
  adding a derived adapter.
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
| `profile does not select a model` | `base.yaml` or `example.yaml` without a model. Use a runnable profile. |
| Model not found | `paths.models_dir` wrong or path not flattened under `/srv/models`. |
| Previously working profile now says `Model not found` | Check for external model-store cleanup. On 2026-12-13 `sc117/` and `mente-ai/` disappeared; `qwen3.6-35b-a3b-apex-quality.yaml` and `uyu-2-28b.yaml` are affected. |
| Adapter not found through `flashalign/...` | `/srv/models/flashalign` symlink missing. Recreate it. |
| OOM at load | Lower `ubatch_size`, then `context_size`; raise `fit_target`; check desktop VRAM on gpu0. |
| OOM on one GPU only | `tensor_split` is unbalanced; move share toward the larger card. |
| Context shorter than configured | `engine.parallel` > 1 divides the window. Keep 1. |
| Port already in use | 8080 chat, 8091 vision, 8093 services. Stop the other profile. |
| `llama run` fails with a `--conversation` error | Known wrapper/engine mismatch. Use `llama serve`. |
| `calico-align` converter refuses | Output exists, checksum mismatch, bad rank/orthonormality, or model architecture mismatch. |
| Fit aborts on `degenerate delta` | Same-quant unchanged layer. Current fitter skips exact-zero deltas; for older copies, skip or use `--min-captured`. |
| `llama config` shows an absolute adapter path | Expected: it canonicalizes the `flashalign` symlink. |
| Environment variable ignored | `base.yaml` outranks `LLAMA_*`. Edit YAML or use a CLI flag. |
| Server left after a test | `pkill -x llama-server`; verify with `pgrep`. |

## 15. Current state and sensible next work

### Downloaded Qwen models awaiting profiles (2026-12-13)

These are stock Unsloth GGUFs under `/srv/models/unsloth/`. They are not
wired into profiles yet.

| File | Size | Notes |
| --- | ---: | --- |
| `Qwen3.8-27B-UD-Q4_K_XL.gguf` | 17.66 GB | `qwen35`; 27B dense; 2-GPU candidate |
| `Qwen3.8-27B-mmproj-F16.gguf` | 0.93 GB | vision projector |
| `mtp-Qwen3.8-27B-Q4_0.gguf` | 1.37 GB | separate MTP draft head |
| `Qwen4-35B-A3B-UD-Q4_K_M-00001-of-00002.gguf` | 23.66 GB | `qwen4exp`; first split shard |
| `Qwen4-35B-A3B-UD-Q4_K_M-00002-of-00002.gguf` | 11.52 GB | second split shard |
| `Qwen4-35B-A3B-mmproj-F16.gguf` | 0.90 GB | vision projector |

The Qwen4 quant is 35.18 GB total, more than the 28 GB of VRAM. Treat memory
placement and Engram offload as unverified until a real load test. The local
CalicoAlign patch/converter now wires `qwen4exp` for attention, shared-expert
and PLE 2D sites; routed 3D experts remain outside the per-site adapter. A
rebuilt and installed `llama.cpp-build` package is required before using it.
Upstream `91ac473` has an SGLang `qwen4exp` backend, but it is pinned to
`Qwen/Qwen3.8-Flash-Next-FP8` (hidden 2560, 48 layers, 512 experts, two 95 GiB
GPUs), not this local Qwen4-35B-A3B GGUF.

Suggested next work:

- Add a stock `qwen3.8-27b` runner on `gpu0,gpu1` with `tensor_split: 11,10`,
  context 32768 or 16384, the MTP head, and the F16 projector. Probe it before
  making it a default.
- Qwen3.8 FlashAlign is ready to test: convert the published upstream
  `qwen38-27b-v1` starter (129 sites, hidden 5120) or fit a local GGUF pair
  with the now-generalized fitter. No Qwen adapter is tracked yet.
- Test Qwen4 memory placement before creating a profile. If it does not fit,
  use CPU/Engram offload or a smaller quant; do not pretend the Q4_K_M fits.
- Qwen4-35B-A3B and Ornith FlashAlign are wired for their 2D
  attention/shared-expert/PLE sites and ready for fit/sweep; routed 3D experts
  remain partial until a combined-MLP graph hook is added.
- Free space is large (~1.1 TB on /srv on 2026-12-27). Check again before a
  35 GB Qwen4 edited-GGUF download.

### General state

- All profiles resolve except `qwen3.6-35b-a3b-apex-quality.yaml`,
  `uyu-2-28b.yaml`, and `qwen3.8-27b-aggressive.yaml`. The `sc117/` and
  `mente-ai/` directories disappeared on 2026-12-13, and the HauhauCS Qwen3.8
  model referenced by the aggressive profile is also absent on 2026-12-27.
  Restore the GGUFs or retire those profiles; do not claim a clean all-profile
  validation until then.
- FlashAlign adapters are tracked in `calico-align/artifacts/`, licensed, and
  swept; default 0.5.
- E4B and 12B fits still use Q4 stock vs Q8 edited. They work, but a same-quant
  refit (download Q8_0 stock) would likely raise captured energy and remove
  quantisation noise, as it did for 31B.
- The 26B-A4B starter is fitted for RedHatAI FP8; applying it to the Unsloth
  Q4_K_XL model is experimental. Probe before trusting it for dataset work.
- The 31B Q/K/V edit remains unrepresentable. The 58-site O+down fit is a
  behavioural approximation. Do not describe it as checkpoint equivalence.
- Qwen3.8 (`qwen35`) has 129 mapped sites; `qwen35moe`, `qwen4exp`, `llama`
  and `muse-glimmer` are wired in CalicoAlign's converter/fitter and local
  llama.cpp patch. No CLI runner adapters for these families are tracked yet.
- The build recipe's licensing is documented in its own repo; keep it that way.
- Disk is finite. Check free space before pulling another Q8 or BF16 model.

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
