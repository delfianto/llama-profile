#!/usr/bin/env python3
"""Fit a rank-1 FlashAlign projection from a stock/abliterated GGUF pair.

For each attention-output and MLP-down weight, this computes
    D = W_stock - W_abliterated
and takes the dominant left singular vector of D as the removed direction.
For a pure abliteration edit D is approximately c * r * (r^T W), so the same
projection applied to the stock weights approximates the edited model.

This is an approximate fit, not an Aevonix profile. It prints the fraction of
each delta captured by the rank-1 term so you can judge the result.
"""
import argparse
import hashlib
import json
import struct
from pathlib import Path

import numpy as np


def load_tensors(path):
    from gguf import GGUFReader

    reader = GGUFReader(path, "r")
    arch = reader.get_field("general.architecture").contents()
    tensors = {t.name: t for t in reader.tensors}
    return arch, tensors


def dequant(tensor):
    from gguf.quants import dequantize

    array = dequantize(tensor.data, tensor.tensor_type)
    return np.asarray(array, dtype=np.float32)


def top_direction(delta, iterations=40, seed=12345):
    """Dominant left singular vector of delta, shape [out, in]."""
    out_dim = delta.shape[0]
    rng = np.random.default_rng(seed)
    vector = rng.standard_normal(out_dim).astype(np.float32)
    vector /= np.linalg.norm(vector)
    for _ in range(iterations):
        projected = delta.T @ vector          # [in]
        vector = delta @ projected            # [out]
        norm = np.linalg.norm(vector)
        if not np.isfinite(norm) or norm == 0:
            raise RuntimeError("degenerate delta")
        vector /= norm
    projected = delta.T @ vector
    sigma = float(np.linalg.norm(projected))
    return vector, sigma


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


SITE_MAP = {
    "attn_output": ("attn_out", "model.language_model.layers.{layer}.self_attn.o_proj.weight"),
    "ffn_down": ("mlp_out", "model.language_model.layers.{layer}.mlp.down_proj.weight"),
}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--stock", type=Path, required=True)
    parser.add_argument("--abliterated", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--name", default="gemma4-e2b-abliterated-fit")
    parser.add_argument("--model-id", default="unsloth/gemma-4-E2B-it-GGUF")
    parser.add_argument("--revision", default="0314792d7f1f7e229411f620751375812bb9faf2")
    parser.add_argument("--sites", default="attn_output,ffn_down",
                        help="comma-separated site kinds to fit")
    parser.add_argument("--min-captured", type=float, default=0.05)
    parser.add_argument("--min-scale", type=float, default=0.25)
    parser.add_argument("--max-scale", type=float, default=8.0)
    args = parser.parse_args()

    selected_sites = {item.strip() for item in args.sites.split(",") if item.strip()}
    unknown_sites = selected_sites - set(SITE_MAP)
    if not selected_sites or unknown_sites:
        raise SystemExit(
            "--sites must be a comma-separated subset of: " + ", ".join(SITE_MAP)
        )

    stock_arch, stock = load_tensors(args.stock)
    abl_arch, abliterated = load_tensors(args.abliterated)
    if stock_arch != "gemma4" or abl_arch != "gemma4":
        raise SystemExit(f"expected gemma4, got {stock_arch}/{abl_arch}")

    names = []
    for name in stock:
        if not name.startswith("blk.") or not name.endswith(".weight"):
            continue
        parts = name.split(".")
        kind = parts[-2]
        if kind not in SITE_MAP or kind not in selected_sites:
            continue
        if name not in abliterated:
            continue
        names.append(name)
    names.sort(key=lambda n: (int(n.split(".")[1]), n))

    hidden = int(stock["token_embd.weight"].shape[0])
    sites = []
    tensors = {}
    stats = []
    for name in names:
        layer = int(name.split(".")[1])
        kind = name.split(".")[-2]
        ws = dequant(stock[name])
        wa = dequant(abliterated[name])
        if ws.shape != wa.shape:
            print(f"skip {name}: shape {ws.shape} != {wa.shape}")
            continue
        delta = ws - wa
        frob = float(np.linalg.norm(delta))
        if frob == 0.0:
            print(f"skip {name}: zero delta")
            continue
        try:
            direction, sigma = top_direction(delta)
        except RuntimeError as exc:
            print(f"skip {name}: {exc}")
            continue
        captured = (sigma * sigma) / (frob * frob) if frob else 0.0
        denom = float(np.linalg.norm(ws.T @ direction))
        scale = frob / denom if denom > 1e-12 else 0.0
        scale = min(max(scale, args.min_scale), args.max_scale)
        stats.append((name, captured, scale))
        if captured < args.min_captured:
            continue
        site_kind, tensor_template = SITE_MAP[kind]
        sites.append({
            "layer": layer,
            "site": site_kind,
            "tensor": tensor_template.format(layer=layer),
            "rank": 1,
            "scale": round(float(scale), 6),
        })
        tensors[f"L{layer}.{site_kind}.Q"] = direction.reshape(1, hidden).copy()

    if not sites:
        raise SystemExit("no usable sites")

    args.out.mkdir(parents=True, exist_ok=True)
    manifest = {
        "name": args.name,
        "model": {
            "id": args.model_id,
            "revision": args.revision,
        },
        "hidden_size": hidden,
        "sites": sites,
        "author": "local rank-1 fit",
        "status": "fit_from_stock_abliterated_delta",
    }
    profile_json = (json.dumps(manifest, indent=2) + "\n").encode()
    (args.out / "profile.json").write_bytes(profile_json)
    write_safetensors(args.out / "profile.safetensors", tensors)
    data = (args.out / "profile.safetensors").read_bytes()
    (args.out / "sha256.json").write_text(json.dumps({
        "profile.json": hashlib.sha256(profile_json).hexdigest(),
        "profile.safetensors": hashlib.sha256(data).hexdigest(),
    }, indent=2) + "\n")

    captured = np.array([s[1] for s in stats])
    scales = np.array([s[2] for s in stats])
    print(json.dumps({
        "sites_considered": len(stats),
        "sites_written": len(sites),
        "captured_mean": round(float(captured.mean()), 4),
        "captured_median": round(float(np.median(captured)), 4),
        "captured_max": round(float(captured.max()), 4),
        "scale_mean": round(float(scales.mean()), 4),
        "scale_min": round(float(scales.min()), 4),
        "scale_max": round(float(scales.max()), 4),
    }, indent=2))
    for name, cap, scale in stats:
        print(f"{name:34s} captured={cap:6.3f} scale={scale:6.3f}")


if __name__ == "__main__":
    main()
