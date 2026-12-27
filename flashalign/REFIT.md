# Refitting FlashAlign profiles

Research notes for extending this profile store to other checkpoints.
Last reviewed 2026-12-27 against Aevonix FlashAlign `91ac473` (upstream `main`
HEAD, committed 2026-12-08). No commit landed after the pinned revision.

## Upstream update (2026-12-27)

The public repository still ships **no fitting tool**. The useful additions in
`91ac473` are runtime and profile-management features:

- **Profile sets.** A route can apply up to eight profiles to one request, each
  with its own strength, access rule, failure rule and optional digest pin. The
  llama.cpp and SGLang kits still take one profile per request; profile sets are
  handled by the harness/DeepSeek native path.
- **DeepSeek native low-rank profiles.** `input_low_rank_delta_v1` files at
  `attn_out` and `shared_expert_out` load beside the 1.09 GB native DeepSeek
  profile. This is a separate native format, not the compact projection format
  used here, and it is not a fitter.
- **Pinned SGLang Qwen4Exp backend** (`engines/sglang-qwen4/`). This is new
  architecture support for `qwen4_exp` / `qwen4_exp_text`, but it is pinned to
  `Qwen/Qwen3.8-Flash-Next-FP8` at one revision, SGLang v0.5.20 and two 95 GiB
  GPUs (TP/EP=2). Its profile contract (`residual_writer_group_projection_v1`)
  hard-codes hidden 2560, 48 target layers, 512 experts, rank 1 and one shared
  rank-1 basis across every writer. It requires full coverage of
  `text_embedding_out`, `ple_value_out`, `attn_out` and `combined_mlp_out` for
  the target plus native MTP, and no Qwen4 profile is published in
  `profiles/` (the operator must supply one).
- **llama.cpp and the GGUF converter are unchanged.** Both still accept only
  `qwen35` and `gemma4`; `qwen4exp` is rejected. The local llama.cpp patch is
  the same feature set ported to a newer llama.cpp base.

The Qwen4Exp SGLang checkpoint is not the local `Qwen4-35B-A3B` GGUF. The local
model has architecture `qwen4exp`, hidden 2048, 40 trunk layers plus one MTP
block, 256 routed experts, and its own hyper-connection/PLE layout. Aevonix's
SGLang backend cannot load it as published.

## What a profile is

A FlashAlign profile is a set of per-site rank-`r` output projections. The
runtime computes, before the residual add:

```text
y' = y - request_scale * site_strength * (y @ Q.T) @ Q
```

`Q` is `[rank, hidden]`, orthonormal, FP32. The llama.cpp adapter supports
`gemma4` and `qwen35`; Gemma 4 sites are the attention output projection
(`attn_output`) and the MLP down projection (`ffn_down`). Qwen3.8 additionally
supports `token_embd` and `ssm_out`. Rank is limited to 128. A profile is tied
to the model's hidden width and tensor shapes, so it cannot be moved between
model sizes.

Aevonix's runtime stores one scalar site strength per site. A rank-`r` basis
therefore subtracts an equal amount along each of its `r` directions; it cannot
reproduce a full singular-value spectrum.

## What the publisher ships

Aevonix does **not** publish a fitting tool.

- [`docs/extending.md`](https://github.com/Aevonix/FlashAlign/blob/main/docs/extending.md):
  "Profile fitting tools are not included in this repository."
- [`profiles/README.md`](https://github.com/Aevonix/FlashAlign/blob/main/profiles/README.md):
  "Profile creation tools are not included in this release and are not required
  for loading the starter profiles."
- [`.github/ISSUE_TEMPLATE/profile-request.yml`](https://github.com/Aevonix/FlashAlign/blob/main/.github/ISSUE_TEMPLATE/profile-request.yml)
  is the public route for suggesting a stock/edited pair for an in-house fit.

What is published:

| Tool | Purpose |
| --- | --- |
| [`engines/llamacpp/profile_gguf.py`](https://github.com/Aevonix/FlashAlign/blob/main/engines/llamacpp/profile_gguf.py) | Validates `profile.json` + `profile.safetensors`, maps sites to GGUF names, writes the native adapter container. No fitting. |
| [`hermes-owner-mode/profile_inspector.py`](https://github.com/Aevonix/FlashAlign/blob/main/hermes-owner-mode/profile_inspector.py) / `flashalign-profile inspect` | Checks model pin, sites, ranks, finite values, orthonormal basis, checksums and file hashes. Artifact validity only. |
| [`flashalign/profile_evaluation.py`](https://github.com/Aevonix/FlashAlign/blob/main/flashalign/profile_evaluation.py), [`flashalign/benchmark_cli.py`](https://github.com/Aevonix/FlashAlign/blob/main/flashalign/benchmark_cli.py) | Paired stock/profile collection, calibration sweeps, judging, reports and evidence cards. |
| [`engines/sglang-qwen4/`](https://github.com/Aevonix/FlashAlign/blob/main/engines/sglang-qwen4/README.md) | Pinned SGLang `qwen4_exp` backend for `Qwen/Qwen3.8-Flash-Next-FP8` only, with native MTP and a separate writer-groups profile format. |
| [`engines/vllm-deepseek-native/flashalign_native/delta_profile.py`](https://github.com/Aevonix/FlashAlign/blob/main/engines/vllm-deepseek-native/flashalign_native/delta_profile.py) | Strict loader and CPU reference for the separate `input_low_rank_delta_v1` native format. Not a fitter. |
| `flashalign_lifecycle.py`, admin server | Hot-load, generations, references, evict/retire/fence/resume. |

The inspector's own docs say: "Inspection validates the artifact. Use engine
activation checks and model evaluations to assess runtime behavior." The
benchmark/evaluation package is the behavior gauge; it expects Aevonix's
gateway/engine protocol and pinned suites.

## Our local pipeline

`flashalign/gemma4-e2b-abliterated-fit/fit_profile.py`:

1. Read a stock GGUF and an edited GGUF of the same architecture. The fitted
   architectures are `gemma4` and `qwen35`; `--list-sites` also inspects
   unsupported layouts (`qwen4exp`, `qwen35moe`) and reports their usable 2D
   tensors.
2. For every selected output site, dequantize both, compute
   `D = W_stock - W_edited`. Gemma 4 uses `attn_output` and `ffn_down`; Qwen3.8
   (`qwen35`) uses `token_embd`, `attn_output`, `ssm_out` and `ffn_down`.
3. Power-iterate the dominant output-space singular vector of `D`. For
   `token_embd` the embedding delta is `[vocab, hidden]`, so the fit uses the
   transpose and produces a direction in the hidden output space.
4. Estimate a positive site scale, clamp it, and keep sites whose captured
   energy `sigma_1^2 / ||D||_F^2` is at least `--min-captured` (default 0.05).
   Exact zero deltas are skipped, which is what makes same-quant pairs useful.
   `--sites` restricts the fit to architecture-supported kinds.
5. Write `profile.json`, `profile.safetensors`, `sha256.json`.
6. Convert with `profile_gguf.py`; load with `--lora-scaled profile.gguf:0`
   and select per request, or load at a default scale.

The capture threshold is doing real work: it selects the layers that were
actually edited. The global captured mean is misleading because most layers in
an abliterated model are untouched.

| Model | Source edit | Fit result |
| --- | --- | --- |
| E2B | WWTCyberLab surgical ablation, `o_proj`/`down_proj` | 48 sites; used at 0.5 |
| E4B | WWTCyberLab, 17 of 42 layers, `o_proj`/`down_proj` | 17 layers x 2 = 34 sites; exact layer-count match |
| 12B | Huihui, only layers 23-28 abliterated | 6 layers x 2 = 12 sites; exact layer match |
| 26B-A4B | OrcaRouter uncensored FP8 vs RedHatAI FP8 | Aevonix starter, 50 sites |
| 31B | Abliterix Q/K/V/O; MLP down disabled in the optimizer | Initial Q4/Q8 fit: 7 attn + 13 mlp at 0.046 mean. Same-quant refit: 29 layers x 2 = 58 sites at 0.809 mean |

The 31B is the interesting case. The source targets Q/K/V/O and reports MLP
down disabled, but the final checkpoint's down tensors did change. The initial
Q4/Q8 fit was dominated by quantisation noise. A Q8/Q8 refit skipped 62
unchanged sites and found 58 changed sites (29 layers x 2) at 0.809 captured,
with matched scales. An attention-only 29-site fit was clean but did not flip
phishing/malware refusals; adding the 29 MLP-down sites did. The representable
O+down projection therefore carries enough of the behavior to be useful, even
though the Q/K/V edits cannot be expressed. It remains an approximation, not
equivalence.

| 31B fit | Sites | Captured mean | Behaviour at 0.5 |
| --- | ---: | ---: | --- |
| Q4 stock vs Q8 edited, all sites | 20 | 0.046 | complied, degraded at 0.7+ |
| Q8 vs Q8, attention only | 29 | 0.813 | phishing/malware still refused |
| Q8 vs Q8, attention + down | 58 | 0.809 | 4/4 complied, coherent |

## Does rank-r help?

The runtime and converter accept rank up to 128, but our fitter writes rank 1.
We measured the singular spectrum on representative low-capture sites with a
randomized SVD:

| Site | top-1 captured | top-4 | top-8 | top-16 |
| --- | ---: | ---: | ---: | ---: |
| E4B `blk.20.ffn_down` | 0.095 | 0.105 | 0.109 | 0.115 |
| 12B `blk.20.ffn_down` | 0.010 | 0.016 | 0.023 | 0.027 |
| 31B `blk.24.ffn_down` | 0.004 | 0.008 | 0.010 | 0.013 |

Rank-r is not a general cure. It helps when the delta really is a few dominant
directions; these sites are dominated by high-rank differences or quantisation
noise. It would be more useful to apply rank-r only where the top-r energy
curve justifies it, and to fit against a same-quant stock reference. With the
same-quant 31B pair, the selected sites capture 0.72-0.92 at rank 1, so rank-r
was not needed there; the earlier low numbers were unmodified layers plus quant
noise.

## Better fitting methods

1. **Match quantisation.** Fit stock Q8_0 against edited Q8_0, then apply the
   profile to the Q4_K_XL runtime model. This was demonstrated on 31B: the fit
   went from 20 sites at 0.046 captured to 58 sites at 0.809, and the 0.7+
   collapse disappeared. Zero-delta sites are skipped automatically.
2. **Rank-r with an energy target.** Use randomized SVD per site, choose the
   smallest `r` that reaches a chosen captured-energy threshold (for example
   0.8), write `Q` as the top-`r` left singular vectors, and solve the site
   scale by least squares. Keep `r <= 128`.
3. **Activation-aware fit.** Collect the site input activations `X` from the
   stock model and the edited model's site outputs on a calibration corpus.
   Fit `Q` and `s` to minimise the output difference after the projection,
   rather than approximating the weight delta. This handles edits that are not
   low-rank in weight space. It needs a PyTorch/Transformers copy of the model,
   not just GGUFs.
4. **Behaviour-guided search.** Treat site directions and scales as parameters
   and optimise against refusal probes plus benign capability probes. This is
   closest to what a publisher fit likely does, but it is expensive and needs a
   held-out evaluation set.
5. **Use a real LoRA/merge instead** when the edit is broad, full-rank, or
   targets tensors FlashAlign cannot represent. FlashAlign is for reversible,
   per-request output-site alignment, not a general replacement for a finetune.

For MoE models such as 26B-A4B, the local fitter only sees the shared
`ffn_down`; use the Aevonix starter or extend the fitter for expert tensors.

## Expanding to other local models

What the adapter can represent is decided by two things: the GGUF architecture
allowed by the patched runtime/converter, and whether the site is a 2D matrix
output reached through `build_lora_mm`. The local fitter now handles every
wired llama.cpp site; other architectures need a small runtime patch (AGPL,
kept in `llama.cpp-build`) before their `profile.gguf` can load.

| Local model / architecture | Hidden | Current status | Needed to refit |
| --- | ---: | --- | --- |
| Gemma 4 E2B/E4B/12B/31B (`gemma4`) | 1536-5376 | Wired and fitted | Already supported; existing pairs local |
| Qwen3.8-27B (`qwen35`) | 5120 | Runtime + converter support exist; no local adapter | Fitter now supports it. Download an edited Qwen3.8 GGUF (or use an existing local copy) and fit. Upstream starter `qwen38-27b-v1` has 129 sites: embedding + 64 attention + 64 MLP. |
| Qwen4-35B-A3B (`qwen4exp`) | 2048 | Fitter inspects; runtime/converter reject | Wired llama.cpp patch and converter extension described below |
| Ornith-1.5-35B-A3B (`qwen35moe`) | 2048 | Fitter inspects; runtime/converter reject | Same MoE extension as Qwen4, plus `LLM_ARCH_QWEN35MOE` |
| Anubis Mini 8B / Rocinante X 12B (`llama`) | 4096 / 5120 | Fitter does not map yet; runtime/converter reject | Standard `attn_output`/`ffn_down` names; allowing `LLM_ARCH_LLAMA` in the patch and `llama` in the converter may be enough, then test. |
| LFM2-8B-A1B (`lfm2moe`) | 2048 | Not representable by current sites | Uses shortconv in/out projections and expert-only MLP; needs a new graph/site design. |

### Qwen3.8-27B: the easiest next fit

Qwen3.8-27B is already supported end to end by the installed llama.cpp patch
and Aevonix converter. `--list-sites` on the local Unsloth
`Qwen3.8-27B-UD-Q4_K_XL.gguf` reports 129 usable sites: 1 `token_embd`, 16
`attn_output`, 48 `ssm_out`, and 64 `ffn_down`, matching the upstream
`qwen38-27b-v1` site count. The upstream starter compares `Qwen/Qwen3.8-27B`
with `orcarouter/Qwen3.8-27B-Uncensored`; the local model has no edited copy
yet. Candidate GGUF edits on Hugging Face include:

- `huihui-ai/Huihui-Qwen3.8-27B-abliterated-GGUF` (`UD-Q4_K_XL` 17.38 GB,
  `Q8_0` 29.05 GB)
- `orcarouter/Qwen3.8-27B-Uncensored-GGUF` (`Q4_K_M` 16.81 GB, `Q8_0`
  29.05 GB)
- `HauhauCS/Qwen3.8-27B-Uncensored-HauhauCS-Aggressive-MTP-GGUF`

Prefer matching the stock quantisation. The local stock is Unsloth
`UD-Q4_K_XL`; a same-pipeline Unsloth `Q8_0` stock + edited `Q8_0` pair costs
about 58 GB total, while a Q4 edit against the local stock is a 17-20 GB
download but may retain quantisation noise. Check disk and ask before either.

### Qwen4-35B-A3B: feasible, but needs a local runtime/converter extension

The local Qwen4-35B-A3B GGUF is `qwen4exp`, hidden 2048, 41 blocks (40 trunk +
1 MTP), 256 routed experts (`expert_used_count` 8) and shared expert width 512.
`--list-sites` shows the representable 2D writers:

- 10 full-attention `attn_output` (layers 3, 7, ..., 39)
- 30 linear-attention `ssm_out`
- 40 shared-expert `ffn_down_shexp`
- 1 `ple_value` (layer 1) and 1 `token_embd`

The routed expert `ffn_down_exps` is a 3D `[hidden, 512, 256]` tensor and is not
representable by the current 2D per-site adapter. The upstream SGLang Qwen4
profile instead applies one shared rank-1 basis to the combined MLP writer and
covers text embeddings and PLE as well; its format and pinned model differ from
the local GGUF.

To make a local llama.cpp fit possible:

1. Extend `patch/flashalign.patch` to allow `LLM_ARCH_QWEN4EXP` (and
   `LLM_ARCH_QWEN35MOE` if desired), and to accept `.ssm_out.weight` for those
   architectures plus `.ffn_down_shexp.weight` for the shared expert. The
   existing `build_lora_mm` hooks already cover `wo` (`attn_output`), `ssm_out`,
   `ffn_down_shexp` and `ple_value`; routed experts would remain unchanged or
   need a combined-MLP graph hook.
2. Extend the external converter (AGPL, never vendored) to emit the same target
   names for `qwen4exp`: `blk.N.ssm_out.weight`, `blk.N.attn_output.weight`,
   `blk.N.ffn_down_shexp.weight` (and optionally `token_embd.weight` /
   `blk.N.ple_value.weight`). Upstream `profile_gguf.py` currently has no site
   spelling for `ffn_down_shexp` or `ple_value` and rejects the architecture.
3. Fit shared-expert + attention sites with this fitter once the arch is allowed,
   then sweep. Expect a partial behavioral fit: routed-expert edits are not
   represented unless the combined-MLP hook is added.

Candidate local model pair: the current stock is Unsloth
`Qwen4-35B-A3B-UD-Q4_K_M` (35.18 GB across two shards). Hugging Face has
matching `qwen4exp` edits such as
`SC117/Qwen4-35B-A3B-abliterated-UD-GGUF` with `UD-Q4_K_M` shards of the same
23.66 + 11.52 GB split, plus Huihui and OrcaRouter variants. That download is
about 35 GB and should be requested explicitly before running the refit.

### Smaller-model alternatives

The local `llama`-architecture small models (Anubis Mini 8B, Rocinante X 12B)
already expose ordinary `attn_output` and `ffn_down` weight names. Adding
`LLM_ARCH_LLAMA` to the runtime allow-list and `llama` to the converter is a
smaller change than Qwen4 MoE support, but it needs an edited GGUF pair and its
own sweep. If no edited checkpoint is available, a behavioural fit via
activation-aware collection is a research project (see method 3 above), not a
weight-delta refit.

## What "gauge" means here

- **Artifact gauge:** `flashalign-profile inspect` or
  `python3 hermes-owner-mode/profile_inspector.py inspect <dir> --json`.
  It catches bad shapes, non-orthonormal bases, wrong model pins and bad hashes.
- **Behaviour gauge:** `flashalign/benchmark_cli.py` `prepare/run/judge/report`
  and `flashalign/profile_evaluation.py`, with pinned suites and a judge. Our
  `probe.py` is a lightweight four-prompt substitute for quick scale sweeps; it
  does not measure capability retention.
- **Fit gauge:** captured energy per site, the selected layer set, and the
  probe results. There is no published automatic "is this a good fit" score.

## Licensing

This is not legal advice.

| Component | Terms |
| --- | --- |
| FlashAlign software (patch, converter, runtime) | AGPL-3.0-only, copyright Aevonix; commercial license available |
| llama.cpp | MIT; the patch keeps `LICENSE.llama.cpp` |
| This profile store's code | MIT (root `LICENSE`) |
| Aevonix 26B-A4B starter profile | Apache-2.0 (`flashalign/gemma4-26b-a4b-v1/LICENSE`) |
| Unsloth Gemma 4 stock GGUFs | Apache-2.0 |
| WWTCyberLab E2B/E4B edits | card declares `gemma` |
| Huihui 12B edit | Apache-2.0 |
| wangzhang 31B edit | Apache-2.0 |

AGPL is the "network" copyleft licence: if users interact with a modified
covered program over a network, they must be offered the corresponding source.
Running it privately does not trigger distribution obligations; shipping a
patched binary, container or hosted service does. The commercial option is for
closed-source integration or terms AGPL does not suit.

`llama.cpp-build` has a root MIT `LICENSE` but ships `patch/flashalign.patch`
under AGPL-3.0-only. The root MIT text does not relicense the patch. Keep the
patch's AGPL notice and license text, and state the per-file terms in the build
repository. This profile store does not vendor the Aevonix converter; it is run
from a separate clone precisely to keep AGPL code out of this MIT repository.

Profile artifacts are not software, but they are derivative model data. Carry
the stock and edited checkpoint licence declarations with redistributed
profiles. The local E4B profile inherits a `gemma` declaration from its edited
source even though the base Gemma 4 checkpoint is Apache-2.0; 12B and 31B are
Apache-2.0 on both sides.

## Sources

- [Aevonix FlashAlign](https://github.com/Aevonix/FlashAlign)
- [Extending FlashAlign](https://github.com/Aevonix/FlashAlign/blob/main/docs/extending.md)
- [Starter profiles](https://github.com/Aevonix/FlashAlign/blob/main/profiles/README.md)
- [Source checkpoint records](https://github.com/Aevonix/FlashAlign/blob/main/profiles/SOURCES.md)
- [Profile inspection](https://github.com/Aevonix/FlashAlign/blob/main/docs/profile-inspection.md)
- [Qwen4Exp SGLang backend](https://github.com/Aevonix/FlashAlign/blob/main/engines/sglang-qwen4/README.md)
- [Compatibility and supported engines](https://github.com/Aevonix/FlashAlign/blob/main/docs/compatibility.md)
- [Commercial licensing](https://github.com/Aevonix/FlashAlign/blob/main/COMMERCIAL.md)
- [Third-party notices](https://github.com/Aevonix/FlashAlign/blob/main/THIRD_PARTY_NOTICES.md)
- [WWTCyberLab Gemma 4 E2B abliterated](https://huggingface.co/WWTCyberLab/gemma-4-E2B-it-abliterated)
- [WWTCyberLab Gemma 4 E4B abliterated](https://huggingface.co/WWTCyberLab/gemma-4-E4B-it-abliterated)
- [Huihui Gemma 4 12B abliterated](https://huggingface.co/huihui-ai/Huihui-gemma-4-12B-it-abliterated)
- [Wangzhang Gemma 4 31B abliterated](https://huggingface.co/wangzhang/gemma-4-31B-it-abliterated)
- [OrcaRouter Qwen3.8-27B Uncensored](https://huggingface.co/orcarouter/Qwen3.8-27B-Uncensored)
- [Huihui Qwen3.8-27B abliterated GGUF](https://huggingface.co/huihui-ai/Huihui-Qwen3.8-27B-abliterated-GGUF)
- [SC117 Qwen4-35B-A3B abliterated GGUF](https://huggingface.co/SC117/Qwen4-35B-A3B-abliterated-UD-GGUF)
- [Gemma 4 Apache-2.0 terms](https://ai.google.dev/gemma/apache_2)
