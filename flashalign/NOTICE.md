# FlashAlign profile notices

This directory contains FlashAlign profile artifacts and fitting notes, not the
FlashAlign runtime. This is not legal advice; keep the source declarations with
any redistributed profile.

## Software

- **FlashAlign** (llama.cpp patch, `profile_gguf.py`, inspector, evaluation
  harness) is **AGPL-3.0-only**, copyright Aevonix Inc and contributors. It is
  not vendored in this MIT repository; the converter is run from a separate
  clone at `/srv/appdata/flashalign-tools`. A commercial licence is available
  from Aevonix. See
  [COMMERCIAL.md](https://github.com/Aevonix/FlashAlign/blob/main/COMMERCIAL.md).
- **llama.cpp** is MIT. Patched builds retain
  `LICENSE.llama.cpp` and the Aevonix notice.
- The **llama-profile repository code** (`fit_profile.py`, `probe.py`, YAML
  profiles) is MIT under the root `LICENSE`.
- **Apache-2.0** text for the profile data here is in
  [`LICENSE-APACHE-2.0`](LICENSE-APACHE-2.0).

## Profiles

| Directory | Stock / base | Edited target | Declared terms |
| --- | --- | --- | --- |
| `gemma4-26b-a4b-v1/` | RedHatAI Gemma 4 26B-A4B FP8; base `google/gemma-4-26B-A4B-it` | OrcaRouter Gemma 4 26B-A4B Uncensored FP8 | Profile Apache-2.0; edited card declares `gemma` |
| `gemma4-e2b/` | `unsloth/gemma-4-E2B-it-GGUF` | WWTCyberLab Gemma 4 E2B abliterated | Base/stock Apache-2.0; edited card declares `gemma` |
| `gemma4-e2b-synthetic/` | Rank-1 unit-direction fixture | none | Local test data |
| `gemma4-e4b-abliterated-fit/` | `unsloth/gemma-4-E4B-it-GGUF` | WWTCyberLab Gemma 4 E4B abliterated, quantized by mradermacher | Base/stock Apache-2.0; edited card declares `gemma` |
| `gemma4-12b-abliterated-fit/` | `unsloth/gemma-4-12b-it-GGUF` | Huihui Gemma 4 12B abliterated | Apache-2.0 on both sides |
| `gemma4-31b-abliterated-fit/` | `unsloth/gemma-4-31B-it-GGUF` | Wangzhang Gemma 4 31B abliterated | Apache-2.0 on both sides |

The local E2B/E4B fits are derived from edited checkpoints whose cards declare
`gemma`; the Apache-2.0 declarations of the Google Gemma 4 base and Unsloth
quantizations do not erase that separate declaration. The 12B and 31B edited
cards declare Apache-2.0 with the Gemma 4 licence link.

Attribution: Google Gemma 4, Unsloth (stock quantizations), WWTCyberLab,
Huihui, Wangzhang, OrcaRouter, RedHatAI, and Aevonix (FlashAlign runtime and the
26B starter profile).

## Upstream notices

- [Aevonix NOTICE](https://github.com/Aevonix/FlashAlign/blob/main/NOTICE.md)
- [Aevonix third-party notices](https://github.com/Aevonix/FlashAlign/blob/main/THIRD_PARTY_NOTICES.md)
- [Aevonix profile sources](https://github.com/Aevonix/FlashAlign/blob/main/profiles/SOURCES.md)
- [Gemma 4 Apache-2.0 terms](https://ai.google.dev/gemma/apache_2)
- [llama.cpp licence](https://github.com/ggml-org/llama.cpp/blob/master/LICENSE)
