#!/usr/bin/env python3
"""Fit a rank-1 FlashAlign projection from a stock/edited GGUF pair.

The llama.cpp FlashAlign adapter and Aevonix converter support the `gemma4`
and dense `qwen35` GGUF architectures. For each selected output site this
computes
    D = W_stock - W_edited
and takes the dominant output-space direction of D as the removed direction.
For a pure abliteration edit D is approximately c * r * (r^T W), so the same
projection applied to the stock weights approximates the edited model.

This is an approximate fit, not an Aevonix profile. It prints the fraction of
each delta captured by the rank-1 term so you can judge the result. Use
--list-sites to inspect any GGUF layout, including models such as qwen4exp
that the current llama.cpp runtime and converter do not wire yet.
"""
import argparse
import hashlib
import json
import struct
from pathlib import Path

import numpy as np


# How GGUF tensor kinds map onto a standard FlashAlign profile site. The
# `tensor` template is the source-model name understood by Aevonix's converter
# (engines/llamacpp/profile_gguf.py); it is not the GGUF tensor name.
ARCH_SPECS = {
    "gemma4": {
        "wired": True,
        "default_sites": ("attn_output", "ffn_down"),
        "sites": {
            "attn_output": {
                "site": "attn_out",
                "tensor": "model.language_model.layers.{layer}.self_attn.o_proj.weight",
            },
            "ffn_down": {
                "site": "mlp_out",
                "tensor": "model.language_model.layers.{layer}.mlp.down_proj.weight",
            },
        },
    },
    "qwen35": {
        "wired": True,
        "default_sites": ("token_embd", "attn_output", "ssm_out", "ffn_down"),
        "sites": {
            "token_embd": {
                "site": "embedding_out",
                "tensor": "model.language_model.embed_tokens.weight",
                "layer": 0,
                "embedding": True,
            },
            "attn_output": {
                "site": "attn_out",
                "tensor": "model.language_model.layers.{layer}.self_attn.o_proj.weight",
            },
            "ssm_out": {
                "site": "attn_out",
                "tensor": "model.language_model.layers.{layer}.linear_attn.out_proj.weight",
            },
            "ffn_down": {
                "site": "mlp_out",
                "tensor": "model.language_model.layers.{layer}.mlp.down_proj.weight",
            },
        },
    },
    # Inspect-only layouts. Upstream FlashAlign has a separate SGLang
    # writer-groups profile for Qwen4Exp; its llama.cpp converter and patch do
    # not accept these GGUF architectures yet.
    "qwen35moe": {
        "wired": False,
        "sites": {
            "token_embd": {
                "site": "embedding_out",
                "tensor": "model.language_model.embed_tokens.weight",
                "layer": 0,
                "embedding": True,
            },
            "attn_output": {
                "site": "attn_out",
                "tensor": "model.language_model.layers.{layer}.self_attn.o_proj.weight",
            },
            "ssm_out": {
                "site": "attn_out",
                "tensor": "model.language_model.layers.{layer}.linear_attn.out_proj.weight",
            },
            "ffn_down_shexp": {
                "site": "mlp_out",
                "tensor": "model.language_model.layers.{layer}.mlp.shared_expert.down_proj.weight",
            },
            "ffn_down_exps": {
                "site": "mlp_out",
                "tensor": "model.language_model.layers.{layer}.mlp.experts.down_proj",
                "fused": True,
            },
        },
    },
    "qwen4exp": {
        "wired": False,
        "sites": {
            "token_embd": {
                "site": "embedding_out",
                "tensor": "model.language_model.embed_tokens.weight",
                "layer": 0,
                "embedding": True,
            },
            "attn_output": {
                "site": "attn_out",
                "tensor": "model.language_model.layers.{layer}.self_attn.o_proj.weight",
            },
            "ssm_out": {
                "site": "attn_out",
                "tensor": "model.language_model.layers.{layer}.linear_attn.out_proj.weight",
            },
            "ple_value": {
                "site": "ple_value_out",
                "tensor": "model.language_model.layers.{layer}.ple.value_proj.weight",
            },
            "ffn_down_shexp": {
                "site": "mlp_out",
                "tensor": "model.language_model.layers.{layer}.mlp.shared_expert.down_proj.weight",
            },
            "ffn_down_exps": {
                "site": "mlp_out",
                "tensor": "model.language_model.layers.{layer}.mlp.experts.down_proj",
                "fused": True,
            },
        },
    },
}


def load_model(path):
    from gguf import GGUFReader

    reader = GGUFReader(path, "r")
    arch = reader.get_field("general.architecture").contents()
    tensors = {t.name: t for t in reader.tensors}
    fields = reader.fields

    def field(name, default=None):
        return fields[name].contents() if name in fields else default

    hidden = field(f"{arch}.embedding_length")
    if hidden is None and "token_embd.weight" in tensors:
        hidden = int(tensors["token_embd.weight"].shape[0])
    if hidden is None:
        raise SystemExit(f"{path}: cannot determine embedding width")
    block_count = field(f"{arch}.block_count")
    nextn = field(f"{arch}.nextn_predict_layers", 0) or 0
    return {
        "arch": arch,
        "tensors": tensors,
        "hidden": int(hidden),
        "block_count": int(block_count) if block_count is not None else None,
        "trunk_layers": int(block_count - nextn) if block_count is not None else None,
        "nextn_layers": int(nextn),
    }


def tensor_layer_and_kind(name):
    if name == "token_embd.weight":
        return 0, "token_embd"
    if not name.startswith("blk.") or not name.endswith(".weight"):
        return None
    parts = name.split(".")
    if len(parts) != 4:
        return None
    return int(parts[1]), parts[2]


def available_sites(model, selected=None):
    """Return [(tensor_name, layer, kind)] for usable 2D site tensors."""
    spec = ARCH_SPECS.get(model["arch"])
    if spec is None:
        return []
    rows = []
    for name in model["tensors"]:
        parsed = tensor_layer_and_kind(name)
        if parsed is None:
            continue
        layer, kind = parsed
        if kind not in spec["sites"]:
            continue
        if selected is not None and kind not in selected:
            continue
        if model["trunk_layers"] is not None and layer >= model["trunk_layers"]:
            continue
        if len(model["tensors"][name].shape) != 2:
            continue
        rows.append((name, layer, kind))
    rows.sort(key=lambda row: (row[1], row[2], row[0]))
    return rows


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


def list_sites(model, selected):
    spec = ARCH_SPECS.get(model["arch"])
    print(json.dumps({
        "arch": model["arch"],
        "wired": bool(spec and spec.get("wired")),
        "hidden_size": model["hidden"],
        "block_count": model["block_count"],
        "trunk_layers": model["trunk_layers"],
        "nextn_layers": model["nextn_layers"],
        "known_kinds": sorted(spec["sites"]) if spec else [],
        "usable_sites": len(available_sites(model, selected)),
    }, indent=2))
    counts = {}
    for name, layer, kind in available_sites(model, selected):
        counts.setdefault(kind, {"count": 0,
                                 "shape": [int(v) for v in model["tensors"][name].shape],
                                 "first": name, "last": name})
        counts[kind]["count"] += 1
        counts[kind]["last"] = name
    for kind, info in sorted(counts.items()):
        print(f"{kind:16s} {info['count']:4d}  gguf_shape={info['shape']}  "
              f"{info['first']} .. {info['last']}")
    return counts


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--stock", type=Path, required=True)
    parser.add_argument("--abliterated", type=Path)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--name", default="gemma4-e2b-abliterated-fit")
    parser.add_argument("--model-id", default="unsloth/gemma-4-E2B-it-GGUF")
    parser.add_argument("--revision", default="0314792d7f1f7e229411f620751375812bb9faf2")
    parser.add_argument("--sites", default=None,
                        help="comma-separated site kinds to fit; defaults depend on architecture")
    parser.add_argument("--min-captured", type=float, default=0.05)
    parser.add_argument("--min-scale", type=float, default=0.25)
    parser.add_argument("--max-scale", type=float, default=8.0)
    parser.add_argument("--list-sites", action="store_true",
                        help="print usable site tensors for --stock and exit")
    args = parser.parse_args()

    stock_model = load_model(args.stock)
    arch = stock_model["arch"]
    spec = ARCH_SPECS.get(arch)

    selected_sites = None
    if args.sites is not None:
        selected_sites = {item.strip() for item in args.sites.split(",") if item.strip()}
        allowed = set(spec["sites"]) if spec else set()
        unknown = selected_sites - allowed
        if not selected_sites or unknown:
            raise SystemExit(
                f"--sites for {arch} must be a comma-separated subset of: "
                + (", ".join(sorted(allowed)) if allowed else "(architecture has no site map)")
            )

    if args.list_sites:
        list_sites(stock_model, selected_sites)
        return

    if not args.abliterated:
        parser.error("--abliterated is required unless --list-sites is used")
    if not args.out:
        parser.error("--out is required unless --list-sites is used")
    if spec is None:
        raise SystemExit(
            f"unsupported GGUF architecture {arch}; "
            "known architectures: " + ", ".join(sorted(ARCH_SPECS))
        )
    if not spec.get("wired"):
        raise SystemExit(
            f"{arch} is not wired into the llama.cpp FlashAlign runtime/converter yet. "
            "Use --list-sites to inspect it, or see flashalign/REFIT.md for the "
            "runtime and converter extension needed."
        )
    if selected_sites is None:
        selected_sites = set(spec["default_sites"])

    edited_model = load_model(args.abliterated)
    if edited_model["arch"] != arch:
        raise SystemExit(f"architecture mismatch: {arch} != {edited_model['arch']}")
    if edited_model["hidden"] != stock_model["hidden"]:
        raise SystemExit(
            f"hidden width mismatch: {stock_model['hidden']} != {edited_model['hidden']}"
        )

    stock = stock_model["tensors"]
    abliterated = edited_model["tensors"]
    hidden = stock_model["hidden"]
    rows = available_sites(stock_model, selected_sites)
    rows = [row for row in rows if row[0] in abliterated]

    sites = []
    tensors = {}
    stats = []
    for name, layer, kind in rows:
        site_spec = spec["sites"][kind]
        is_embedding = bool(site_spec.get("embedding"))
        ws = dequant(stock[name])
        wa = dequant(abliterated[name])
        if ws.shape != wa.shape:
            print(f"skip {name}: shape {ws.shape} != {wa.shape}")
            continue
        if is_embedding:
            if ws.shape[1] != hidden:
                print(f"skip {name}: output width {ws.shape[1]} != {hidden}")
                continue
            delta = ws - wa
            frob = float(np.linalg.norm(delta))
            if frob == 0.0:
                print(f"skip {name}: zero delta")
                continue
            try:
                direction, sigma = top_direction(delta.T)
            except RuntimeError as exc:
                print(f"skip {name}: {exc}")
                continue
            denom = float(np.linalg.norm(ws @ direction))
        else:
            if ws.shape[0] != hidden:
                print(f"skip {name}: output width {ws.shape[0]} != {hidden}")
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
            denom = float(np.linalg.norm(ws.T @ direction))
        del ws, wa, delta

        captured = (sigma * sigma) / (frob * frob) if frob else 0.0
        scale = frob / denom if denom > 1e-12 else 0.0
        scale = min(max(scale, args.min_scale), args.max_scale)
        stats.append((name, captured, scale))
        if captured < args.min_captured:
            continue
        site_kind = site_spec["site"]
        if is_embedding:
            site_layer = int(site_spec.get("layer", 0))
            site_tensor = site_spec["tensor"]
        else:
            site_layer = layer
            site_tensor = site_spec["tensor"].format(layer=layer)
        sites.append({
            "layer": site_layer,
            "site": site_kind,
            "tensor": site_tensor,
            "rank": 1,
            "scale": round(float(scale), 6),
        })
        tensors[f"L{site_layer}.{site_kind}.Q"] = direction.reshape(1, hidden).copy()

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
        "name": args.name,
        "architecture": arch,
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
