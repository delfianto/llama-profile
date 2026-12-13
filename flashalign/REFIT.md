# Refitting FlashAlign profiles

Research notes for extending this profile store to other checkpoints.
Last reviewed 2026-12-13 against Aevonix FlashAlign `91ac473`.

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
| [`engines/vllm-deepseek-native/flashalign_native/delta_profile.py`](https://github.com/Aevonix/FlashAlign/blob/main/engines/vllm-deepseek-native/flashalign_native/delta_profile.py) | Strict loader and CPU reference for the separate `input_low_rank_delta_v1` native format. Not a fitter. |
| `flashalign_lifecycle.py`, admin server | Hot-load, generations, references, evict/retire/fence/resume. |

The inspector's own docs say: "Inspection validates the artifact. Use engine
activation checks and model evaluations to assess runtime behavior." The
benchmark/evaluation package is the behavior gauge; it expects Aevonix's
gateway/engine protocol and pinned suites.

## Our local pipeline

`flashalign/gemma4-e2b-abliterated-fit/fit_profile.py`:

1. Read a stock GGUF and an edited GGUF of the same architecture.
2. For every `blk.N.attn_output.weight` and `blk.N.ffn_down.weight`, dequantize
   both, compute `D = W_stock - W_edited`.
3. Power-iterate the dominant left singular vector of `D`.
4. Estimate a positive site scale, clamp it, and keep sites whose captured
   energy `sigma_1^2 / ||D||_F^2` is at least `--min-captured` (default 0.05).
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
| 31B | Abliterix, Q/K/V/O projection, MLP down disabled | 7 `attn_out` + 13 `mlp_out`; not representable by this adapter |

The 31B mismatch is structural. FlashAlign only applies at `attn_output` and
`ffn_down`. The Abliterix edit changes Q/K/V as well, and explicitly disables
the MLP down projection. The 13 `mlp_out` entries in our 31B fit are therefore
not a faithful model of the edit, and the Q/K/V part cannot be expressed. That
matches the sweep: 0.5 changes behavior but keeps disclaimers; 0.7 and above
degrade quickly.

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
curve justifies it, and to fit against a same-quant stock reference.

## Better fitting methods

1. **Match quantisation.** Fit stock Q8_0 against edited Q8_0, then apply the
   profile to the Q4_K_XL runtime model. Our current E4B/12B/31B fits use Q4
   stock against Q8 edited, which adds a high-rank quantisation residual.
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
- [Commercial licensing](https://github.com/Aevonix/FlashAlign/blob/main/COMMERCIAL.md)
- [Third-party notices](https://github.com/Aevonix/FlashAlign/blob/main/THIRD_PARTY_NOTICES.md)
- [WWTCyberLab Gemma 4 E2B abliterated](https://huggingface.co/WWTCyberLab/gemma-4-E2B-it-abliterated)
- [WWTCyberLab Gemma 4 E4B abliterated](https://huggingface.co/WWTCyberLab/gemma-4-E4B-it-abliterated)
- [Huihui Gemma 4 12B abliterated](https://huggingface.co/huihui-ai/Huihui-gemma-4-12B-it-abliterated)
- [Wangzhang Gemma 4 31B abliterated](https://huggingface.co/wangzhang/gemma-4-31B-it-abliterated)
- [Gemma 4 Apache-2.0 terms](https://ai.google.dev/gemma/apache_2)
