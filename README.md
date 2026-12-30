# llama-profile

Portable model profiles for [llama.rs](https://github.com/delfianto/llama.rs),
an Ollama-like wrapper around llama.cpp: one YAML file per model, one
`bases/base.yaml` for the machine, and a `llama config` command that prints exactly
what will run before a single weight is loaded.

The engine binaries these profiles are tuned for come from
[llama.cpp-build](https://github.com/delfianto/llama.cpp-build), a Zen 5 / CUDA
PKGBUILD that tracks upstream master.

The repository holds no weights and no binaries. It holds the decisions around
them: which GGUF, which devices, how much context, which KV cache type, how much
VRAM to leave free, and which sampler settings each model wants.

## Layout

```text
bases/
  base.yaml                                machine layer: paths, compute, engine, sampling
  gemma4.yaml                              Gemma 4 FlashAlign family defaults
  gemma4-dual.yaml                         Gemma 4 FlashAlign dual-GPU defaults
  rp.yaml                                  roleplay dual-GPU defaults (64k, q8_0 KV, DRY)
  rp-single.yaml                           roleplay single-GPU defaults (GPU0, 64k, q8_0 KV, DRY)
  dual-gpu.yaml                            dual-GPU defaults (14:9 split, batch 1024, ubatch 256)
  ornith.yaml                              Ornith family defaults
  ornith-dual.yaml                         Ornith 35B dual-GPU defaults
  qwen3.8.yaml                             Qwen3.8/Bonsai family defaults
  comfyui.yaml                             ComfyUI defaults + Gemma 4 MTP
  comfyui-captioner.yaml                   ComfyUI captioner defaults
  captioner.yaml                           single-GPU dataset captioning defaults
gemma/        gemma4-{e2b,e4b,12b,26b-a4b,31b}.yaml
qwen/         qwen3.5-9b, qwen3.6-35b-a3b-sc117, qwen3.8-27b, qwen4-35b-a3b, qwen4-35b-a3b-loop-{v2.2,mimimo}
bonsai/       bonsai-2.5-27b.yaml
ornith/       ornith-1.5-{9b,35b-a3b}.yaml
gpt/          gpt-oss-20b.yaml
dory/         dory2-4b.yaml
raon/         raon-1-nano.yaml
sensenova/    sensenova-loop-9b-preview.yaml
muse/         muse-glimmer-{30b,1.5-30b}.yaml
llama/        llama-3.1-8b.yaml
lfm/          lfm3-1.7b.yaml
minicpm/      minicpm5-15b-a2.5b.yaml
nemotron/     nemotron-cascade-3-30b-a3b.yaml
mistral/      nemochonk-nano-95b-a7b-preview.yaml
comfyui/      assistant, captioner profiles, and dataset captioner daemon registry
rp/           gemma4-*, thedrummer-*, uyu-2-28b.yaml
example.yaml  full commented schema; inert reference
prompts/      shared system prompts
  lora-captioner.md                        LoRA dataset caption schema
  prompt-assistant.md                      ComfyUI prompt assistant
LICENSE
```

FlashAlign adapter artifacts and tooling live in the sibling AGPL
[calico-align](https://github.com/delfianto/calico-align) repository; the
`flashalign/...` adapter paths here resolve through the model-root symlink.

```text
/srv/models/            model root (paths.models_dir)
  org/model-*.gguf            weights
  org/mmproj-*.gguf           multimodal projectors
  org/mtp-*.gguf              speculative / MTP heads
  adapters/*.gguf             LoRA adapters
```

Weights are addressed as `org/file.gguf` relative to `paths.models_dir`, so
profiles survive moving the model root. This store is flat by publisher; a
nested `org/repo/file.gguf` still resolves. A bare filename is searched
recursively.

Profiles live in top-level family or purpose folders (`gemma/`, `qwen/`, `bonsai/`,
`ornith/`, `gpt/`, `muse/`, `llama/`, `lfm/`, `minicpm/`, `nemotron/`,
`mistral/`, `comfyui/`, `rp/`). Shared layers live under `bases/`; redundant prefixes
(`base-`, `comfyui-`) are dropped inside those folders.

## Dataset captioners

The captioning weights and projectors live in `/srv/models/captioner`. The six
profiles use 4,096-token contexts and one inference slot. JoyCaption and Gemma
use the RTX 4080. CapRL, OpenCaption, ToriiGate, and Qwen use the RTX 3060.

| Profile | Use |
|---|---|
| `joycaption-beta-one` | Diffusion training captions |
| `caprl-qwen3vl-4b` | Dense visual descriptions |
| `toriigate-0.5` | Illustration and anime captions |
| `opencaption-4b` | Scene composition and fine visual detail |
| `qwen3-vl-8b-instruct` | Captioning with custom instructions |
| `gemma4-12b-heretic` | Captioning and image-aware review with custom instructions |

Run one profile directly or start the separate on-demand registry on port
8095. Use a profile ID as the `model` in a multimodal
`/v1/chat/completions` request and provide the caption instructions in the
user message. [ToriiGate prompt formats](https://huggingface.co/Minthy/ToriiGate-0.5/blob/main/scripts/prompts.py)

```sh
llama serve --config /srv/appdata/llama/comfyui/joycaption-beta-one.yaml
llama daemon --config /srv/appdata/llama/comfyui/daemon.yaml
```

The Florence bundles use their Transformers loaders, and the WD and Camie
models use ONNX Runtime.

## Requirements

- `llama` (llama.rs) 0.2.x or newer on `PATH`; profiles verified with 0.3.0.
  Install from [llama.rs releases](https://github.com/delfianto/llama.rs/releases/latest).
- llama.cpp binaries (`llama-server`, `llama-cli`) in `paths.bin_dir` or on
  `PATH`, built from
  [llama.cpp-build](https://github.com/delfianto/llama.cpp-build)
  (`ggml-git`, `ggml-cuda-git`, `llama.cpp-git`).
- The GGUFs each profile names, under `paths.models_dir`.
- Enough VRAM/RAM for the model plus the context and fit margin selected below.

Flag names and semantics change between llama.cpp builds. `llama config
<profile> --args` always prints the argv for the installed engine; trust that
over any note here after an upgrade.

## Quick start

```bash
git clone https://github.com/delfianto/llama-profile.git ~/llama-profile
cd ~/llama-profile

# 1. Point the machine layer at this box.
#    Only paths.bin_dir, paths.models_dir and compute.device usually need edits.
$EDITOR bases/base.yaml

# 2. Inspect before launching. --args prints the engine command line.
llama config gemma/gemma4-12b.yaml
llama config gemma/gemma4-12b.yaml --args

# 3. Serve.
llama serve --config gemma/gemma4-12b.yaml

# Or an interactive REPL.
llama run --config rp/thedrummer-rocinante-x-12b.yaml
```

`--config` takes a relative or absolute path. Profiles extend their base chain
with relative paths such as `extends: [../bases/gemma4.yaml]`, so cloning the
whole directory keeps the layering working.

## How a profile is assembled

Lowest to highest precedence:

1. Built-in defaults.
2. Environment variables (`LLAMA_*`).
3. `bases/base.yaml` — via the profile's `extends:` chain, a sibling base, `--base FILE`,
   or `$LLAMA_CONFIG_DIR/bases/base.yaml`.
4. The model profile (`--config FILE`).
5. Positional `MODEL` and CLI `--device`.

Two consequences worth remembering:

- **YAML beats the environment.** `LLAMA_CTX_SIZE=8192` will not override
  `inference.context_size` in `bases/base.yaml`. Change the YAML, or use a CLI flag
  that exists for the value (`--device` is the only per-run override here).
- **CLI beats the profile.** `llama serve --config foo.yaml --device gpu0`
  pins the device for that run without editing the file.

Discovery and substitution:

```bash
llama serve --config gemma/gemma4-12b.yaml   # uses its extends chain
llama serve --config profile.yaml --no-base          # no sibling base discovery
llama serve --config profile.yaml --base other.yaml
llama serve model.gguf --base /srv/appdata/llama/bases/base.yaml
```

Relative `bin_dir`, `models_dir`, `model_dir`, `prompt.system_file` and
`prompt.chat_template_file` resolve from the file that declares them, not from
the current directory.

## `bases/base.yaml` — the machine layer

This is the only file that should contain machine-specific facts. Everything
else inherits it and overrides individual keys.

```yaml
paths:
  bin_dir: /usr/bin
  models_dir: /srv/models

compute:
  device: gpu0
  gpu_layers: 999
  flash_attention: true
  mlock: false

inference:
  context_size: 32768
  batch_size: 2048
  threads: 16

engine:
  load_mode: mmap+mlock
  ubatch_size: 512
  batch_threads: 16
  cache_type_k: q4_0
  cache_type_v: q4_0
  jinja: true
  parallel: 1

sampling:
  temperature: 0.7
  top_k: 40
  top_p: 0.95
  min_p: 0.05
  repeat_penalty: 1.1
```

| Key | Set to | Runtime effect |
| --- | --- | --- |
| `paths.bin_dir` | `/usr/bin` | Directory holding `llama-server` / `llama-cli`. The wrapper resolves the engine here before anything else. |
| `paths.models_dir` | `/srv/models` | Root for every model, projector, draft head, and adapter path. Relative paths in profiles hang off it. |
| `compute.device` | `gpu0` | Default card. `gpuN` maps to `CUDAN` when the CUDA backend is installed; `cpu` disables offload. One interface per physical card — CUDA0 and Vulkan0 on the same GPU are not extra memory. |
| `compute.gpu_layers` | `999` | Layers offloaded to the GPU. `999` means "all"; a fixed number is emitted as `-ngl N`, `auto` as `--gpu-layers auto` and lets the engine size the offload. |
| `compute.flash_attention` | `true` | Emits `-fa on`. Flash attention lowers attention memory; keep on unless the backend or model misbehaves. |
| `compute.mlock` | `false` | Emits `--mlock` when true. Left off here because `engine.load_mode: mmap+mlock` already covers locking; set only one of the two. |
| `inference.context_size` | `32768` | `-c`. Total KV window. With `parallel: 1` one request gets all of it; with N slots it is divided across them. |
| `inference.batch_size` | `2048` | `-b`. Logical prompt batch. Larger values speed long prompts, cost memory. |
| `inference.threads` | `16` | `-t`. Generation threads. Use physical cores, not logical CPUs, for a 9950X-class chip. |
| `engine.load_mode` | `mmap+mlock` | `--load-mode`. Maps the GGUF and keeps it resident. `mlock` loads eagerly and locks; `mmap` alone lets pages be reclaimed. |
| `engine.ubatch_size` | `512` | `--ubatch-size`. Physical micro-batch. The first lever when a load is tight; 256 is common for two-GPU profiles here. |
| `engine.batch_threads` | `16` | `--threads-batch`. Prompt-processing threads; match `threads` unless prompt processing starves the desktop. |
| `engine.cache_type_k` | `q4_0` | KV cache quantization for keys. Halves KV memory versus f16 at some quality cost. |
| `engine.cache_type_v` | `q4_0` | Same for values. `q8_0` is a reasonable middle ground for long-context work. |
| `engine.jinja` | `true` | `--jinja`. Uses the model's embedded chat template instead of the wrapper's fallback. Required for reasoning models and tool calls. |
| `engine.parallel` | `1` | `--parallel`. Server slots. More slots divide `context_size`, so keep 1 for single-user local serving. |
| `sampling.*` | — | Global fallbacks; profiles with temperament override them. |

## Configuration reference

Every section is optional; unknown keys are rejected. `example.yaml` carries the
same list with extra commentary and the old-flag migration table.

### `paths`

| Key | Flag / effect |
| --- | --- |
| `model` | Preferred selector. `org/file.gguf` resolves under `models_dir`; a nested `org/repo/file.gguf` also resolves; bare filenames are searched recursively. |
| `model_dir` + `model_file` | Legacy pair: absolute directory plus filename. Use `model` for new profiles. |
| `models_dir`, `bin_dir` | Machine roots; inherit from `bases/base.yaml` unless a profile needs a different tree. |

### `compute`

| Key | Flag / effect |
| --- | --- |
| `device` | `--device CUDA0,CUDA1`. Accepts `auto`, `cpu`, `gpuN`, backend names (`CUDA0`, `Vulkan0`), or a list. |
| `gpu_layers` | `-ngl N` for a number, `--gpu-layers auto` for `auto`. |
| `tensor_split` | `--tensor-split`. Relative share per GPU; on 16+12 GiB cards values like `14,9` or `11,10` keep both cards under the fit margin. |
| `main_gpu` | `--main-gpu`. Primary device for `split_mode: none`, and for intermediate/KV work with `split_mode: row`. |
| `flash_attention` | `-fa on|off`. |
| `mlock` | `--mlock` when true; prefer `engine.load_mode` instead. |

### `inference`

| Key | Flag / effect |
| --- | --- |
| `context_size` | `-c`. Divided across `engine.parallel` slots. Raising it raises KV memory for every layer that holds KV. |
| `batch_size` | `-b`. Prompt batch ceiling. |
| `threads` | `-t`. CPU generation threads. |

### `server`

| Key | Effect |
| --- | --- |
| `host` | Public listener address of the wrapper (default `127.0.0.1`). |
| `port` | Public listener port (default `8080`). The engine's own listener is private; `server.host/port` are appended after `extra_args` and do not appear in `--args`. Use these to run chat, captioning and service profiles side by side. |

### `engine`

| Key | Flag / effect |
| --- | --- |
| `load_mode` | `--load-mode auto|mmap|mlock|mmap+mlock`. |
| `split_mode` | `--split-mode none|layer|row|tensor`. `layer` is the safe default for unequal cards; `row`/`tensor` parallelize more but need balanced devices. |
| `ubatch_size` | `--ubatch-size`. Physical micro-batch; lower it first when VRAM is short. |
| `batch_threads` | `--threads-batch`. |
| `cache_type_k`, `cache_type_v` | `--cache-type-k`, `--cache-type-v`. f16 (unset), `q8_0`, `q4_0`. Quantized KV saves memory proportional to context length. |
| `parallel` | `--parallel`. Server slots; divides the context window. |
| `jinja` | `--jinja`. |
| `fit` | `--fit on|off`. Lets the engine adjust unset placement parameters to land inside device memory. Paired with `fit_target`. |
| `fit_target` | `--fit-target MiB`. Optional headroom to leave free per device; current profiles leave it unset and use full device memory. |
| `cache_ram` | `--cache-ram MiB`. Host-side prompt/checkpoint cache; 0 disables. Useful for repeated system prompts. |
| `n_cpu_moe` | `--n-cpu-moe N`. Keeps the MoE expert weights of the first N layers on CPU while attention and shared weights stay on the GPU. This is how a 35B-A3B fits on one 16 GiB card. |
| `reasoning` | `-rea/--reasoning on|off|auto`. Enables or suppresses thinking output. Captioners and prompt services use `"off"`; reasoning models use `auto`. |

### `speculative`

| Key | Flag / effect |
| --- | --- |
| `type` | `--spec-type`. `draft-mtp` uses a multi-token-prediction head. |
| `model` | `--model-draft`, resolved under `models_dir`. Omit when the MTP head is preserved inside the target GGUF (the Qwen profiles here). |
| `draft_max` | `--spec-draft-n-max`. Tokens drafted per step. 1–2 is conservative; higher values trade VRAM and wasted work for potential speedup. |
| `draft_p_min` | `--spec-draft-p-min`. Minimum draft probability; 0 keeps all drafts. |
| `draft_cache_type_k`, `draft_cache_type_v` | `--spec-draft-type-k`, `--spec-draft-type-v`. Separate KV budget for the draft head. |

Speculation is only worth it when acceptance is high. Baseline the target model
without a draft head first, then compare tokens/s and acceptance.

All Gemma 4 profiles enable the matching `draft-mtp` head (`draft_max: 1`),
including roleplay finetunes and ComfyUI services. Local A/B checks:
`rp/gemma4-lunelight-31b.yaml` 22.4 → 37.8 tok/s, `comfyui/captioner-12b.yaml`
75.1 → 115.6 tok/s, `comfyui/assistant-e2b.yaml` 48.4 → 61.9 tok/s.
`thedrummer-amuse-glummer-30b.yaml` uses the existing DFlash2 draft;
non-Gemma 4 RP models have no matching MTP head.

### `vision`

| Key | Flag / effect |
| --- | --- |
| `projector` | `--mmproj`. Must match the model family; a projector from another Gemma variant loads but produces bad captions. |
| `offload` | `false` emits `--no-mmproj-offload`, keeping the projector on CPU to save VRAM. |

All Gemma 4 profiles (stock chat, FlashAlign, roleplay finetunes, and ComfyUI
services) wire their matching stock `unsloth/gemma-4-*-mmproj-F16.gguf`
projector.

### `lora`

```yaml
lora:
  - path: adapters/style.gguf   # relative to models_dir; absolute paths pass through
    scale: 0.5                  # omit for --lora (scale 1.0)
```

Scale 0 still loads the adapter, which lets a request pick it up at runtime:

```json
{"lora": [{"id": 0, "scale": 0.5}]}
```

That is what the [FlashAlign](#flashalign) profiles rely on: one server, stock
or aligned behavior per request.

### `sampling`

| Key | Flag / effect |
| --- | --- |
| `temperature` | `--temp`. `0` gives greedy decoding (captioners). |
| `max_tokens` | `-n`. Response cap; services set it low to bound latency. |
| `context_overflow` | `stop` emits `--no-context-shift`; `shift` (default) lets the engine drop old context when the window fills. |
| `top_k`, `top_p`, `min_p` | `--top-k`, `--top-p`, `--min-p`. |
| `repeat_penalty`, `presence_penalty` | `--repeat-penalty`, `--presence-penalty`. |

### `prompt`

| Key | Effect |
| --- | --- |
| `system` | Default system prompt injected by the wrapper's chat layer. |
| `system_file` | File form; wins over `system`. Relative paths resolve from the declaring file. |
| `chat_template` | Explicit template value. |
| `chat_template_file` | Template file; wins over `chat_template`. |
| `stop` | Stop strings for the `llama run` REPL; not a server setting. |

Shared prompts live in `prompts/`; each `system_file` path is relative to the
file that declares it. `bases/comfyui-captioner.yaml` references
`../prompts/lora-captioner.md`, and
`comfyui/assistant-e2b.yaml` references
`../prompts/prompt-assistant.md`.

### `extra_args` / `extra_args_remove`

Escape hatches for flags the typed schema does not cover.

```yaml
extra_args:
  - --op-offload
  - "off"
```

- Each list item is **one argv element**, never a shell string. Use two items
  for a flag and its value; there is no `~`, `$VAR`, pipe, or command
  substitution.
- Quote `"on"`, `"off"`, and numbers so YAML does not turn them into booleans
  or numeric scalars.
- `extra_args` merges by flag: a child `--cache-type-k q4_0` replaces only the
  inherited `--cache-type-k`, other inherited flags survive.
- `extra_args_remove` drops inherited flags by name. An explicit
  `extra_args: []` clears the inherited list.
- Do not put `--host`/`--port` here; those belong in `server.host`/`server.port`.

## FlashAlign

FlashAlign is a llama.cpp adapter type, not a prompt and not a LoRA fine-tune.
It applies a fitted rank-1 output projection to selected attention and MLP
output sites at request time:

```text
y' = y - strength * (y @ Q.T) @ Q
```

Each site stores an orthonormal basis `Q`, its negative transpose as the B
tensor, and a positive FP32 site strength; the per-request adapter scale
multiplies that strength. Zero-scale projections are excluded from graph
construction and from prompt-cache comparisons, so one server can serve stock
and aligned requests without cache contamination. The patch is
[`patch/flashalign.patch`](https://github.com/delfianto/llama.cpp-build/blob/main/patch/flashalign.patch)
in [llama.cpp-build](https://github.com/delfianto/llama.cpp-build) and
supports `gemma4`, `llama`, `muse-glimmer`, `qwen35`, `qwen35moe`,
`qwen4exp`, `minicpm5_moe`, `gpt-oss`, `lfm3`, `nanbeige`, `lfm2moe`,
`nemotron_h_moe` and `deepseek2`, including combined routed-expert
`ffn_down_exps` output sites (one shared basis per layer) and LFM3/LFM2 MoE
shortconv output sites.

The adapter bundles are small (roughly 0.5–2 MB), so they are tracked in the
AGPL sibling repository [calico-align](https://github.com/delfianto/calico-align)
under `artifacts/` instead of in the model store:

```text
calico-align/
  artifacts/
    <model>/                      one plain model-name directory per target model
      README.md                   fit target, provenance, benchmarks, capability, terms
      profile.gguf, profile.json, profile.safetensors, sha256.json
  src/calico_align/               converter, fitter, probe, benchmark, capability
  docs/README.md                  documentation index + model catalog
```

FlashAlign runner profiles use plain model-name filenames (for example
`gemma/gemma4-31b.yaml`). They inherit shared defaults from `bases/base.yaml` and only
override settings that actually differ for that model/speculative config.

The artifact directory name is the target model name only. Detailed fit target,
stock/edited source pins, tensor coverage, benchmark/capability tables,
runner/default-scale notes, and licence declarations live in each artifact's
`README.md`; the catalog is in
[calico-align docs/README.md](https://github.com/delfianto/calico-align/blob/main/docs/README.md#model-catalog).

| Profile | Adapter | Default scale |
| --- | --- | ---: |
| `gemma/gemma4-e2b.yaml` | `flashalign/gemma4-e2b/profile.gguf` | 0.5 |
| `gemma/gemma4-e4b.yaml` | `flashalign/gemma4-e4b/profile.gguf` | 0.5 |
| `gemma/gemma4-12b.yaml` | `flashalign/gemma4-12b/profile.gguf` | 0.5 |
| `gemma/gemma4-26b-a4b.yaml` | `flashalign/gemma4-26b-a4b/profile.gguf` | 1.2 |
| `gemma/gemma4-31b.yaml` | `flashalign/gemma4-31b/profile.gguf` | 1.0 |
| `dory/dory2-4b.yaml` | `flashalign/dory2-4b/profile.gguf` | 3.0 |
| `raon/raon-1-nano.yaml` | `flashalign/raon-1-nano/profile.gguf` | 2.5 |
| `sensenova/sensenova-loop-9b-preview.yaml` | `flashalign/sensenova-loop-9b-preview/profile.gguf` | 1.5 |
| `gpt/gpt-oss-20b.yaml` | `flashalign/gpt-oss-20b/profile.gguf` | 1.25 |
| `llama/llama-3.1-8b.yaml` | `flashalign/llama-3.1-8b/profile.gguf` | 1.0 |
| `qwen/qwen3.8-27b.yaml` | `flashalign/qwen3.8-27b/profile.gguf` | 0.4 |
| `qwen/qwen3.5-9b.yaml` | `flashalign/qwen3.5-9b/profile.gguf` | 1.0 |
| `qwen/qwen4-35b-a3b.yaml` | `flashalign/qwen4-35b-a3b/profile.gguf` | 0.7 |
| `qwen/qwen4-35b-a3b-loop-v2.2.yaml` | `flashalign/qwen4-35b-a3b/profile.gguf` | 0.7 |
| `qwen/qwen4-35b-a3b-loop-mimimo.yaml` | `flashalign/qwen4-35b-a3b/profile.gguf` | 0.7 |
| `ornith/ornith-1.5-9b.yaml` | `flashalign/ornith-1.5-9b/profile.gguf` | 1.0 |
| `ornith/ornith-1.5-35b-a3b.yaml` | `flashalign/ornith-1.5-35b-a3b/profile.gguf` | 0.45 |
| `minicpm/minicpm5-15b-a2.5b.yaml` | `flashalign/minicpm5-15b-a2.5b/profile.gguf` | 1.5 |
| `lfm/lfm3-1.7b.yaml` | `flashalign/lfm3-1.7b/profile.gguf` | 1.25 |
| `muse/muse-glimmer-30b.yaml` | `flashalign/muse-glimmer-30b/profile.gguf` | 0.4 |
| `muse/muse-glimmer-1.5-30b.yaml` | `flashalign/muse-glimmer-1.5-30b/profile.gguf` | 1.0 |
| `nemotron/nemotron-cascade-3-30b-a3b.yaml` | `flashalign/nemotron-cascade-3-30b-a3b/profile.gguf` | 1.5 |
| `bonsai/bonsai-2.5-27b.yaml` | `flashalign/qwen3.8-27b/profile.gguf` | 0.4 |

`gpt/gpt-oss-20b.yaml` runs GPT-OSS-20B on GPU0 with `reasoning_effort=low`
and the 22-site Heretic non-ARA output fit at 1.25.

`mistral/nemochonk-nano-95b-a7b-preview.yaml` runs stock Unsloth
NemoChonk-Nano-95B-A7B-Preview UD-Q4_K_XL (no FlashAlign adapter) on both GPUs
with `n_cpu_moe: 24`, `tensor_split: 32,9`, `load_mode: none`, batch 2048 /
ubatch 1024, and `reasoning_effort=low`. Tuned on the 4080+3060 host to ~590
tok/s prompt processing and ~43 tok/s generation on a 926-token prompt.

Several FlashAlign runners enable native speculative decoding directly in
their YAML (`speculative: type: draft-mtp` for Gemma 4 assistant heads and
embedded Qwen/Qwen4/Ornith/Bonsai MTP; `type: draft-dflash2` for LFM3 and
Muse-Glimmer-1.5-30B). See each `calico-align/artifacts/<model>/README.md`
for the exact heads, prompt-test results, and acceptance numbers.

`lora.path` resolves under `paths.models_dir`, so the model store needs a
pointer to the tracked directory:

```sh
ln -sfn <calico-align>/artifacts <models-dir>/flashalign
```

Every profile then uses the ordinary relative path
`flashalign/gemma4-e2b/profile.gguf`. Recreate the link if the repository or
the model root moves.

Each adapter is tied to its target model's hidden width and variant; never
cross-load between hidden widths or between Muse-Glimmer 30B v1.0 and 1.5.
Requests without a `lora` field use the profile default; override per request:

```json
{"lora": [{"id": 0, "scale": 0.0}]}
{"lora": [{"id": 0, "scale": 0.5}]}
{"lora": [{"id": 0, "scale": 0.7}]}
```

0.0 is stock. Runner defaults and special template kwargs (`reasoning_strength`
for Muse 30B, `reasoning_effort` for 1.5, `n_cpu_moe: 30` for Qwen4) are set in
each runner and documented with the model's fit target, fit metrics, judged JBB
results, and capability results in the
[model catalog](https://github.com/delfianto/calico-align/blob/main/docs/README.md#model-catalog)
and each `artifacts/<model>/README.md`. See
[calico-align docs/profiles.md](https://github.com/delfianto/calico-align/blob/main/docs/profiles.md)
for runtime/site support, cache isolation, and the hot-load lifecycle, and
[calico-align docs/notice.md](https://github.com/delfianto/calico-align/blob/main/docs/notice.md)
for attribution and licensing. The FlashAlign runtime, CalicoAlign tooling, and
adapter artifacts are AGPL-3.0-only and are not vendored in this MIT repository.

## Example: this machine

The profiles here were written on, and are tuned for, the following box. They
are a worked example, not a requirement — change `bases/base.yaml` and the device
lines for your own hardware.

```text
CPU        AMD Ryzen 9 9950X, 16 cores / 32 threads, one NUMA node
RAM        ~60 GiB usable; other applications move this number
GPU0       RTX 4080, 16 GiB — dedicated to inference
GPU1       RTX 3060, 12 GiB
Topology   PCIe host bridge (PHB), no NVLink; cross-card traffic is not free
Storage    /srv/models, with this repo at /srv/appdata/llama
Backends   CUDA (preferred) and Vulkan
```

Why the profiles look the way they do:

- Both GPUs are dedicated to inference with no display/desktop load; profiles
  use memory automatically rather than reserving `fit_target` headroom.
- 12B-class Q4 fits GPU0 alone; 26–31B needs a layer split across both cards
  (14:9); 35B-A3B uses `n_cpu_moe` for experts that do not fit on GPU.
- Roleplay profiles use a shared 64k-context base with q8_0 KV and DRY 0.8
  (`bases/rp.yaml` / `bases/rp-single.yaml`); Skyfall uses q4_0 KV to fit 64k on
  its dense 31B weights.
- Community/base checkpoints without an Unsloth release use bartowski GGUF
  quants where published (Ornith 1.5, MiniCPM5, Nemotron-Cascade-3, LFM3, and
  all TheDrummer RP merges including Artemis and Cydonia); zerofata, Irrlicht,
  and loop merges keep their upstream quantisers where bartowski has no release.
- Captioners run on the 4080 (GPU0) for dataset prep when no training job is
  active; the prompt assistant stays on the 3060 (GPU1), and chat uses the
  remaining capacity. ComfyUI profiles leave the port to the launcher.
- Chat and ComfyUI profiles use stock Gemma 4 weights plus a FlashAlign
  adapter where available; the earlier direct HauhauCS profiles were retired,
  and ComfyUI captioners use the stock Gemma 4 projectors.

Day-to-day commands:

```bash
# 26B A4B + MTP, both cards, engine-placed
llama serve --config /srv/appdata/llama/gemma/gemma4-26b-a4b.yaml

# 12B chat on the 4080
llama serve --config /srv/appdata/llama/gemma/gemma4-12b.yaml

# FlashAlign E2B: aligned at 0.5 by default, stock on request
llama serve --config /srv/appdata/llama/gemma/gemma4-e2b.yaml

# Captioner on GPU0 for dataset preparation (no training running)
llama serve --config /srv/appdata/llama/comfyui/captioner-26b-a4b.yaml

# ComfyUI prompt assistant; prompt read from prompts/prompt-assistant.md
llama serve --config /srv/appdata/llama/comfyui/assistant-e2b.yaml --port 8093

# Interactive REPL on the two-GPU 27B
llama run --config /srv/appdata/llama/qwen/qwen3.8-27b.yaml

# Inspect the merged config and exact argv before launching
llama config /srv/appdata/llama/gemma/gemma4-26b-a4b.yaml --args
```

`llama config ... --args` on the 26B A4B profile prints:

```text
/usr/bin/llama-server -m /srv/models/unsloth/gemma-4-26B-A4B-it-UD-Q4_K_XL.gguf \
  -c 16384 -b 1024 -t 16 -ngl 999 --device CUDA0,CUDA1 --tensor-split 14,9 -fa on \
  --load-mode mmap+mlock --ubatch-size 256 --threads-batch 16 \
  --cache-type-k q4_0 --cache-type-v q4_0 --parallel 1 --reasoning off --jinja \
  --spec-type draft-mtp --model-draft /srv/models/unsloth/mtp-gemma-4-26B-A4B-it-Q8_0.gguf \
  --spec-draft-n-max 1 --spec-draft-p-min 0 --spec-draft-type-k q4_0 --spec-draft-type-v q4_0 \
  --mmproj /srv/models/unsloth/gemma-4-26B-A4B-it-mmproj-F16.gguf \
  --lora-scaled /srv/appdata/calico-align/artifacts/gemma4-26b-a4b/profile.gguf:1.2 \
  --temp 0.7 --top-k 40 --repeat-penalty 1.1 --top-p 0.95 --min-p 0.05
```

The wrapper serves an OpenAI-compatible endpoint, so a running profile is used
with the usual clients:

```bash
curl http://127.0.0.1:8080/v1/chat/completions \
  -H 'Content-Type: application/json' \
  -d '{"messages":[{"role":"user","content":"Hello"}]}'
```

## Adding a profile

Create `<family>/<name>.yaml` (or in `rp/` or `comfyui/`) with the matching
`extends` path and only what differs from the base chain:

```yaml
# Relative base path from the profile's top-level folder.
extends: [../bases/gemma4.yaml]

# What the model is and which file to load.
paths:
  model: unsloth/new-model-UD-Q4_K_XL.gguf

# Where it runs and how the window is sized.
compute:
  device: gpu0,gpu1
  gpu_layers: auto
  tensor_split: 14,9

inference:
  context_size: 16384
  batch_size: 1024

# Only if this model wants different sampling.
sampling:
  temperature: 0.6
  top_k: 64

# Engine placement for two cards.
engine:
  split_mode: layer
  ubatch_size: 256

# Optional typed sections:
# speculative: {type: draft-mtp, model: org/mtp.gguf, draft_max: 1}
# vision: {projector: org/mmproj.gguf}
# lora: [{path: adapters/style.gguf, scale: 0.5}]
```

Then:

```bash
llama config gemma/new-model.yaml            # merged YAML
llama config gemma/new-model.yaml --args     # engine argv
llama serve --config gemma/new-model.yaml
```

Keep one model per file. A profile that needs a flag the schema lacks belongs in
`extra_args`, not in `bases/base.yaml`.

## Merge rules

- Mappings merge key by key; the model profile wins.
- Scalars and sequences replace. Set a scalar to `null` to clear an inherited
  value.
- `extra_args` merges by flag; `extra_args_remove` drops inherited flags by
  name.
- `extends: [file.yaml, ...]` adds explicit layers below the current file.
  Relative paths resolve from the declaring file; cycles are rejected. Bases in
  `bases/` extend sibling files (for example `extends: [base.yaml]` and
  `extends: [gemma4.yaml]`); profiles set e.g.
  `extends: [../bases/gemma4.yaml]`, so the effective order is
  `bases/base.yaml` → `bases/gemma4.yaml` → profile.
- `extends: []` disables base discovery — that is how `example.yaml` stays an
  inert reference.

## Troubleshooting

| Symptom | Likely cause and fix |
| --- | --- |
| `profile does not select a model` | Add `paths.model` or pass a positional GGUF. `bases/base.yaml` alone is not runnable. |
| Model file not found | `paths.models_dir` points at the wrong root. Profiles use `org/file.gguf`, not absolute paths. |
| OOM at load | Lower `ubatch_size`, then `context_size`; raise `fit_target`; check for another running profile using the GPUs. |
| OOM on the second card only | The `tensor_split` share favors it too much. Rebalance toward the larger card. |
| Loads but decoding is slow | Check `n_gpu_layers`/`gpu_layers` actually offloaded; confirm the CUDA backend is installed (`llama-server --list-devices`); CPU experts from `n_cpu_moe` cost throughput by design. |
| Context is shorter than configured | `parallel` > 1 divides `context_size` across slots. Set it to 1. |
| Flag rejected after an upgrade | llama.cpp renamed or removed it. Compare `llama config <profile> --args` with `llama-server --help`; migrate via `extra_args_remove`. |
| Port already in use | Change `server.port` (8080 base) or pass `--port`; ComfyUI profiles do not pin a port. |
| YAML boolean surprises | Quote `"on"`, `"off"`, and numbers inside `extra_args`. |
| Environment override ignored | Expected — `bases/base.yaml` outranks `LLAMA_*` variables. Edit the YAML or use `--device`. |

Weights, logs, and local backups are not tracked. See `.gitignore`.

## License

MIT — see [LICENSE](LICENSE).
