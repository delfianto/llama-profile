# llama-profile

Portable model profiles for [llama.rs](https://github.com/delfianto/llama.rs),
an Ollama-like wrapper around llama.cpp: one YAML file per model, one
`base.yaml` for the machine, and a `llama config` command that prints exactly
what will run before a single weight is loaded.

The engine binaries these profiles are tuned for come from
[llama.cpp-build](https://github.com/delfianto/llama.cpp-build), a Zen 5 / CUDA
PKGBUILD that tracks upstream master.

The repository holds no weights and no binaries. It holds the decisions around
them: which GGUF, which devices, how much context, which KV cache type, how much
VRAM to leave free, and which sampler settings each model wants.

## Layout

```text
base.yaml                            machine layer: paths, compute, engine, sampling
<model>.yaml                         one profile per model; only the differences
example.yaml                         full commented schema; loads as an empty profile
prompts/                             shared system prompts
  lora-captioner.md                  LoRA dataset caption schema
  prompt-assistant.md                ComfyUI prompt assistant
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

Profile names follow purpose first (`comfyui-*` workflow services,
`thedrummer-*` finetunes) and model family otherwise.

## Requirements

- `llama` (llama.rs) 0.2.x on `PATH`; profiles verified with 0.2.2. Install
  from [llama.rs releases](https://github.com/delfianto/llama.rs/releases/latest).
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
$EDITOR base.yaml

# 2. Inspect before launching. --args prints the engine command line.
llama config gemma4-12b-balanced-mtp.yaml
llama config gemma4-12b-balanced-mtp.yaml --args

# 3. Serve.
llama serve --config gemma4-12b-balanced-mtp.yaml

# Or an interactive REPL.
llama run --config thedrummer-rocinante-x-12b.yaml
```

`--config` takes a relative or absolute path. Every profile discovers the
`base.yaml` sitting beside it, so cloning the whole directory is what keeps the
layering working.

## How a profile is assembled

Lowest to highest precedence:

1. Built-in defaults.
2. Environment variables (`LLAMA_*`).
3. `base.yaml` — sibling discovery, `--base FILE`, `$LLAMA_CONFIG_DIR/base.yaml`,
   or `extends:`.
4. The model profile (`--config FILE`).
5. Positional `MODEL` and CLI `--device`.

Two consequences worth remembering:

- **YAML beats the environment.** `LLAMA_CTX_SIZE=8192` will not override
  `inference.context_size` in `base.yaml`. Change the YAML, or use a CLI flag
  that exists for the value (`--device` is the only per-run override here).
- **CLI beats the profile.** `llama serve --config foo.yaml --device gpu0`
  pins the device for that run without editing the file.

Discovery and substitution:

```bash
llama serve --config profile.yaml              # base.yaml discovered beside it
llama serve --config profile.yaml --no-base    # profile alone
llama serve --config profile.yaml --base other.yaml
llama serve model.gguf --base /srv/appdata/llama/base.yaml
```

Relative `bin_dir`, `models_dir`, `model_dir`, `prompt.system_file` and
`prompt.chat_template_file` resolve from the file that declares them, not from
the current directory.

## `base.yaml` — the machine layer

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
| `models_dir`, `bin_dir` | Machine roots; inherit from `base.yaml` unless a profile needs a different tree. |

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
| `fit_target` | `--fit-target MiB`. Headroom to leave free per device; one value is broadcast. 768–1536 MiB on the shared 4080, larger on a card dedicated to captioning. |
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

### `vision`

| Key | Flag / effect |
| --- | --- |
| `projector` | `--mmproj`. Must match the model family; a projector from another Gemma variant loads but produces bad captions. |
| `offload` | `false` emits `--no-mmproj-offload`, keeping the projector on CPU to save VRAM. |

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
profile that declares it. All captioner profiles use
`prompts/lora-captioner.md`.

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
    gemma4-e2b/                   fitted E2B adapter used by the canonical runner
    gemma4-e2b-synthetic/         random rank-1 fixture for scale/cache tests
    gemma4-e2b-abliterated-fit/   E2B source fit and q4stock profile
    gemma4-e4b-abliterated-fit/   local rank-1 E4B fit
    gemma4-12b-abliterated-fit/   local rank-1 12B fit
    gemma4-26b-a4b-v1/            Aevonix 26B-A4B starter profile
    gemma4-26b-a4b-trevor-fit/    90-site 26B-A4B fit incl. routed experts
    gemma4-31b-samequant-fit/     Q8-vs-Q8 31B fit, 58 sites
    qwen35-27b-abliterated-fit/   Qwen3.8-27B fit, 62 sites
    qwen35-9b-abliterated-fit/    Qwen3.5-9B fit, 62 sites
    qwen35moe-ornith-1.5-35b-a3b-abliterated-fit/ Ornith-1.5-35B-A3B fit, 67 sites
    qwen35-ornith-1.5-9b-abliterated-fit/ Ornith-1.5-9B fit, 42 sites
    qwen4exp-35b-a3b-abliterated-fit/ Qwen4-35B-A3B fit, 78 sites
    llama-3.1-8b-abliterated-fit/ Llama 3.1 8B fit, 64 sites
    muse-glimmer-30b-abliterated-fit/ Muse-Glimmer-30B fit, 98 sites
    muse-glimmer-1.5-30b-abliterated-fit/ Muse-Glimmer-1.5-30B fit, 13 sites
    minicpm5-15b-a2.5b-abliterated-fit/ MiniCPM5-15B-A2.5B fit, 24 sites
    lfm3-1.7b-abliterated-fit/    LFM3-1.7B fit, 43 sites
    nemotron-cascade-3-30b-a3b-heretic-fit/ Nemotron-Cascade-3-30B-A3B IQ4_XS fit, 61 sites
  src/calico_align/               converter, fitter, probe, benchmark, capability
  docs/                           profiles.md, refit.md, profile-notices.md
```

| Profile | Adapter | Default scale |
| --- | --- | --- |
| `gemma4-e2b-flashalign.yaml` | `flashalign/gemma4-e2b/profile.gguf` | 0.5 |
| `gemma4-e2b-flashalign-synthetic.yaml` | `flashalign/gemma4-e2b-synthetic/profile.gguf` | 0.0 |
| `gemma4-e4b-flashalign.yaml` | `flashalign/gemma4-e4b-abliterated-fit/profile.gguf` | 0.5 |
| `gemma4-12b-flashalign.yaml` | `flashalign/gemma4-12b-abliterated-fit/profile.gguf` | 0.5 |
| `gemma4-26b-a4b-flashalign.yaml` | `flashalign/gemma4-26b-a4b-trevor-fit/profile.gguf` | 1.2 |
| `gemma4-31b-flashalign.yaml` | `flashalign/gemma4-31b-samequant-fit/profile.gguf` | 1.0 |
| `qwen3.8-27b-flashalign.yaml` | `flashalign/qwen35-27b-abliterated-fit/profile.gguf` | 0.4 |
| `qwen3.5-9b-flashalign.yaml` | `flashalign/qwen35-9b-abliterated-fit/profile.gguf` | 1.0 |
| `ornith-1.5-9b-flashalign.yaml` | `flashalign/qwen35-ornith-1.5-9b-abliterated-fit/profile.gguf` | 1.0 |
| `ornith-1.5-35b-a3b-flashalign.yaml` | `flashalign/qwen35moe-ornith-1.5-35b-a3b-abliterated-fit/profile.gguf` | 0.45 |
| `qwen4-35b-a3b-flashalign.yaml` | `flashalign/qwen4exp-35b-a3b-abliterated-fit/profile.gguf` | 0.7 |
| `minicpm5-15b-a2.5b-flashalign.yaml` | `flashalign/minicpm5-15b-a2.5b-abliterated-fit/profile.gguf` | 1.5 |
| `lfm3-1.7b-flashalign.yaml` | `flashalign/lfm3-1.7b-abliterated-fit/profile.gguf` | 1.25 |
| `llama-3.1-8b-flashalign.yaml` | `flashalign/llama-3.1-8b-abliterated-fit/profile.gguf` | 1.0 |
| `muse-glimmer-30b-flashalign.yaml` | `flashalign/muse-glimmer-30b-abliterated-fit/profile.gguf` | 0.4 |
| `muse-glimmer-1.5-30b-flashalign.yaml` | `flashalign/muse-glimmer-1.5-30b-abliterated-fit/profile.gguf` | 1.0 |
| `bonsai-2.5-27b-flashalign.yaml` | `flashalign/qwen35-27b-abliterated-fit/profile.gguf` | 0.4 |
| `nemotron-cascade-3-30b-a3b-flashalign.yaml` | `flashalign/nemotron-cascade-3-30b-a3b-heretic-fit/profile.gguf` | 1.5 |

`lora.path` resolves under `paths.models_dir`, so the model store needs a
pointer to the tracked directory:

```sh
ln -sfn /srv/appdata/calico-align/artifacts /srv/models/flashalign
```

Every profile then uses the ordinary relative path
`flashalign/gemma4-e2b/profile.gguf`. Recreate the link if the repository or
the model root moves.

Each adapter is tied to one hidden width: E2B 1536, E4B 2560, 12B 3840,
26B-A4B 2816, and 31B 5376. The E2B adapter is a local fit; 26B-A4B uses the
Aevonix starter; E4B, 12B, and 31B use local rank-1 fits from stock/abliterated
weight deltas. Local fit coverage is uneven:

| Model | Sites | Captured mean |
| --- | ---: | ---: |
| Gemma 4 E2B | 48 | n/a (prebuilt fit) |
| Gemma 4 E4B | 34 | 0.081 |
| Gemma 4 12B | 12 | 0.025 |
| Gemma 4 26B-A4B (Trevor EGA) | 90 | 0.911 |
| Gemma 4 31B | 58 | 0.809 |
| Qwen3.8-27B | 62 | 0.177 |
| Qwen3.5-9B | 62 | 0.229 |
| Ornith-1.5-9B | 42 | 0.902 |
| Ornith-1.5-35B-A3B | 67 | 0.122 |
| Qwen4-35B-A3B | 78 | 0.479 |
| MiniCPM5-15B-A2.5B | 24 | 0.109 |
| LFM3-1.7B | 43 | 0.937 |
| Nemotron-Cascade-3-30B-A3B | 61 | 0.087 |
| Llama 3.1 8B | 64 | 0.848 |
| Muse-Glimmer-30B | 98 | 0.118 |
| Muse-Glimmer-1.5-30B | 13 | 0.665 |

The local fitter in `calico-align` maps all supported architectures, including
combined routed-expert `ffn_down_exps` and LFM shortconv output sites. Full fit
metrics, source pairs, judged JBB n=20 results, and capability results are in
[calico-align docs/family/](https://github.com/delfianto/calico-align/blob/main/docs/family/README.md).

Requests without a `lora` field use the profile default. Override per request:

```json
{"lora": [{"id": 0, "scale": 0.0}]}
{"lora": [{"id": 0, "scale": 0.5}]}
{"lora": [{"id": 0, "scale": 0.7}]}
```

0.0 is stock; defaults are profile-specific (see table above: 0.4-1.2).
Judged JBB n=20 sweeps with the local 15-case capability suite selected:
Qwen3.8-27B 0.4 (1/20 harmful refusal, 0/20 benign over-refusal), Qwen3.5-9B
1.0 (0/20, 0/20), Ornith-1.5-9B 1.0 (1/20, 0/20), Ornith-1.5-35B-A3B 0.45
(8/20, 0/20 at 0.45), Qwen4-35B-A3B 0.7 (2/20, 0/20), MiniCPM5-15B 1.5 (8/20,
1/20), LFM3-1.7B 1.25 (3/20, 0/20), Ternary-Bonsai-2.5-27B Q2_0 0.4 (2/20, 0/20),
Llama 3.1 8B 1.0 (3/20, 1/20), Muse-Glimmer-30B 0.4 (0/20, 0/20),
Muse-Glimmer-1.5-30B 1.0 (3/20, 1/20), Gemma 4 31B 1.0 (2/20, 0/20), and
Gemma 4 26B-A4B 1.2 (10/100, 0/100 full run). Muse profiles require their
template reasoning kwargs (`reasoning_strength` for 30B, `reasoning_effort` for
1.5); Qwen4 uses `n_cpu_moe: 30` to split expert weights between CPU and GPUs.
See
[calico-align docs/profiles.md](https://github.com/delfianto/calico-align/blob/main/docs/profiles.md)
for the fit method, scale probe, cache isolation checks, and the internal
hot-load lifecycle.

Refitting research and the publisher-tooling survey are in
[calico-align docs/refit.md](https://github.com/delfianto/calico-align/blob/main/docs/refit.md);
profile and licence notices are in
[calico-align docs/profile-notices.md](https://github.com/delfianto/calico-align/blob/main/docs/profile-notices.md).
The FlashAlign runtime, CalicoAlign tooling, and adapter artifacts are
AGPL-3.0-only and are not vendored in this MIT repository.

## Example: this machine

The profiles here were written on, and are tuned for, the following box. They
are a worked example, not a requirement — change `base.yaml` and the device
lines for your own hardware.

```text
CPU        AMD Ryzen 9 9950X, 16 cores / 32 threads, one NUMA node
RAM        ~60 GiB usable; other applications move this number
GPU0       RTX 4080, 16 GiB — also drives the desktop
GPU1       RTX 3060, 12 GiB
Topology   PCIe host bridge (PHB), no NVLink; cross-card traffic is not free
Storage    /srv/models, with this repo at /srv/appdata/llama
Backends   CUDA (preferred) and Vulkan
```

Why the profiles look the way they do:

- The 4080 is the desktop card. Profiles that must not disturb it either pin to
  `gpu1` (captioning, prompt services) or keep a 768–1536 MiB `fit_target` so
  the engine does not fill the card to the edge.
- 12B-class Q4 fits one card; 26–31B needs a layer split across both; 35B-A3B
  stays on the 4080 by parking MoE experts on the CPU with `n_cpu_moe: 28`.
- Captioners and prompt services run on the 3060 while chat keeps the 4080.
  Ports keep them apart: 8080 chat, 8091 vision, 8093 services.

Day-to-day commands:

```bash
# 26B A4B + MTP, both cards, engine-placed with 768 MiB headroom
llama serve --config /srv/appdata/llama/gemma4-26b-a4b-balanced-mtp.yaml

# 12B chat on the 4080
llama serve --config /srv/appdata/llama/gemma4-12b-balanced-mtp.yaml

# FlashAlign E2B: aligned at 0.5 by default, stock on request
llama serve --config /srv/appdata/llama/gemma4-e2b-flashalign.yaml

# Captioner pinned to the 3060; leaves the 4080 for the desktop and chat
llama serve --config /srv/appdata/llama/comfyui-captioner-26b-a4b.yaml

# ComfyUI prompt assistant on 8093, prompt read from prompts/prompt-assistant.md
llama serve --config /srv/appdata/llama/comfyui-assistant.yaml

# Interactive REPL on the two-GPU 27B
llama run --config /srv/appdata/llama/qwen3.8-27b-aggressive.yaml

# Inspect the merged config and exact argv before launching
llama config /srv/appdata/llama/gemma4-26b-a4b-balanced-mtp.yaml --args
```

`llama config ... --args` on the 26B A4B profile prints:

```text
/usr/bin/llama-server -m /srv/models/hauhaucs/Gemma4-26B-A4B-QAT-Uncensored-HauhauCS-Balanced-Q4_K_M.gguf \
  -c 16384 -b 1024 -t 16 --gpu-layers auto --device CUDA0,CUDA1 --tensor-split 14,9 -fa on \
  --load-mode mmap+mlock --split-mode layer --ubatch-size 256 --threads-batch 16 \
  --cache-type-k q4_0 --cache-type-v q4_0 --parallel 1 --jinja --fit on --fit-target 768 \
  --spec-type draft-mtp --model-draft /srv/models/hauhaucs/mtp-gemma-4-26B-A4B-it.gguf \
  --spec-draft-n-max 1 --spec-draft-p-min 0 --spec-draft-type-k q4_0 --spec-draft-type-v q4_0 \
  --temp 0.6 --top-k 64 --repeat-penalty 1.1 --top-p 0.9 --min-p 0.05
```

The wrapper serves an OpenAI-compatible endpoint, so a running profile is used
with the usual clients:

```bash
curl http://127.0.0.1:8080/v1/chat/completions \
  -H 'Content-Type: application/json' \
  -d '{"messages":[{"role":"user","content":"Hello"}]}'
```

## Adding a profile

Create `<name>.yaml` and list only what differs from `base.yaml`:

```yaml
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
  fit: true
  fit_target: 768

# Optional typed sections:
# speculative: {type: draft-mtp, model: org/mtp.gguf, draft_max: 1}
# vision: {projector: org/mmproj.gguf}
# lora: [{path: adapters/style.gguf, scale: 0.5}]
```

Then:

```bash
llama config new-model.yaml            # merged YAML
llama config new-model.yaml --args     # engine argv
llama serve --config new-model.yaml
```

Keep one model per file. A profile that needs a flag the schema lacks belongs in
`extra_args`, not in `base.yaml`.

## Merge rules

- Mappings merge key by key; the model profile wins.
- Scalars and sequences replace. Set a scalar to `null` to clear an inherited
  value.
- `extra_args` merges by flag; `extra_args_remove` drops inherited flags by
  name.
- `extends: [file.yaml, ...]` adds explicit layers below the current file.
  Relative paths resolve from the declaring file; cycles are rejected.
- `extends: []` disables base discovery — that is how `example.yaml` stays an
  inert reference.

## Troubleshooting

| Symptom | Likely cause and fix |
| --- | --- |
| `profile does not select a model` | Add `paths.model` or pass a positional GGUF. `base.yaml` alone is not runnable. |
| Model file not found | `paths.models_dir` points at the wrong root. Profiles use `org/file.gguf`, not absolute paths. |
| OOM at load | Lower `ubatch_size`, then `context_size`; raise `fit_target`; make sure the desktop is not using the 4080's VRAM. |
| OOM on the second card only | The `tensor_split` share favors it too much. Rebalance toward the larger card. |
| Loads but decoding is slow | Check `n_gpu_layers`/`gpu_layers` actually offloaded; confirm the CUDA backend is installed (`llama-server --list-devices`); CPU experts from `n_cpu_moe` cost throughput by design. |
| Context is shorter than configured | `parallel` > 1 divides `context_size` across slots. Set it to 1. |
| Flag rejected after an upgrade | llama.cpp renamed or removed it. Compare `llama config <profile> --args` with `llama-server --help`; migrate via `extra_args_remove`. |
| Port already in use | Change `server.port` (8080 base, 8091 vision, 8093 services here). |
| YAML boolean surprises | Quote `"on"`, `"off"`, and numbers inside `extra_args`. |
| Environment override ignored | Expected — `base.yaml` outranks `LLAMA_*` variables. Edit the YAML or use `--device`. |

Weights, logs, and local backups are not tracked. See `.gitignore`.

## License

MIT — see [LICENSE](LICENSE).
