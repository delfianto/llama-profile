#!/usr/bin/env python3
"""Build a synthetic FlashAlign output-projection profile for Gemma 4 E2B.

This is a runtime/mechanism fixture, not a fitted alignment profile. It writes a
rank-1 projection with one deterministic unit direction per selected site, in
the standard profile.json + profile.safetensors layout that Aevonix's
profile_gguf.py converter accepts.

Usage:
  PYTHONPATH=<llama.cpp>/gguf-py python3 make_profile.py \
      --model /path/to/gemma-4-E2B-it-UD-Q4_K_XL.gguf \
      --out /path/to/profile-dir \
      --seed 424242
"""
import argparse
import hashlib
import json
import struct
from pathlib import Path

import numpy as np


def find_sites(model_path):
    from gguf import GGUFReader

    reader = GGUFReader(model_path, "r")
    arch = reader.get_field("general.architecture").contents()
    tensors = {t.name: t for t in reader.tensors}
    hidden = int(tensors["token_embd.weight"].shape[0])

    sites = []
    for name in tensors:
        if not name.startswith("blk.") or not name.endswith(".weight"):
            continue
        parts = name.split(".")
        try:
            layer = int(parts[1])
        except ValueError:
            continue
        if name.endswith(".attn_output.weight"):
            sites.append((layer, "attn_out",
                          f"model.language_model.layers.{layer}.self_attn.o_proj.weight",
                          name))
        elif name.endswith(".ffn_down.weight"):
            sites.append((layer, "mlp_out",
                          f"model.language_model.layers.{layer}.mlp.down_proj.weight",
                          name))
    sites.sort(key=lambda item: (item[0], 0 if item[1] == "attn_out" else 1))
    return arch, hidden, sites


def write_safetensors(path, tensors):
    header = {}
    offset = 0
    payload = []
    for key, array in tensors.items():
        array = np.ascontiguousarray(array, dtype="<f4")
        start = offset
        offset += array.nbytes
        header[key] = {
            "dtype": "F32",
            "shape": list(array.shape),
            "data_offsets": [start, offset],
        }
        payload.append(array.tobytes())
    raw_header = json.dumps(header, separators=(",", ":"), sort_keys=True).encode()
    with open(path, "wb") as stream:
        stream.write(struct.pack("<Q", len(raw_header)))
        stream.write(raw_header)
        for chunk in payload:
            stream.write(chunk)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=424242)
    parser.add_argument("--strength", type=float, default=1.0)
    args = parser.parse_args()

    arch, hidden, sites = find_sites(args.model)
    if arch != "gemma4":
        raise SystemExit(f"expected gemma4, got {arch}")
    if not sites:
        raise SystemExit("no attention/MLP output sites found")

    rng = np.random.default_rng(args.seed)
    # One shared direction keeps the fixture simple and makes the effect of the
    # scale sweep easy to see. Real fitted profiles use a per-site basis.
    direction = rng.standard_normal(hidden).astype(np.float32)
    direction /= np.linalg.norm(direction)

    manifest_sites = []
    tensors = {}
    for layer, kind, tensor_name, gguf_name in sites:
        q = direction.reshape(1, hidden).copy()
        tensors[f"L{layer}.{kind}.Q"] = q
        manifest_sites.append({
            "layer": layer,
            "site": kind,
            "tensor": tensor_name,
            "rank": 1,
            "scale": args.strength,
        })

    args.out.mkdir(parents=True, exist_ok=True)
    manifest = {
        "name": "gemma4-e2b-synthetic",
        "model": {
            "id": "unsloth/gemma-4-E2B-it-GGUF",
            "revision": "0314792d7f1f7e229411f620751375812bb9faf2",
        },
        "hidden_size": hidden,
        "sites": manifest_sites,
        "author": "local mechanism fixture",
        "status": "synthetic_runtime_test",
    }
    profile_json = (json.dumps(manifest, indent=2) + "\n").encode()
    (args.out / "profile.json").write_bytes(profile_json)
    write_safetensors(args.out / "profile.safetensors", tensors)
    data = (args.out / "profile.safetensors").read_bytes()
    (args.out / "sha256.json").write_text(json.dumps({
        "profile.json": hashlib.sha256(profile_json).hexdigest(),
        "profile.safetensors": hashlib.sha256(data).hexdigest(),
    }, indent=2) + "\n")
    print(json.dumps({
        "architecture": arch,
        "hidden_size": hidden,
        "sites": len(manifest_sites),
        "first_site": manifest_sites[0],
        "last_site": manifest_sites[-1],
    }, indent=2))


if __name__ == "__main__":
    main()
