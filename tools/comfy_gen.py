#!/usr/bin/env python3
"""Minimal ComfyUI API client for FLUX.2 Klein 4B text-to-image.

Usage:
  python3 tools/comfy_gen.py --prompt "..." --out art/raw/test.png
Options: --width --height --steps --cfg --seed --negative --prefix
Prints the saved file path. Requires the local ComfyUI server on :8188.
"""
import argparse
import json
import os
import time
import urllib.request
import urllib.parse
import uuid

HOST = os.environ.get("COMFY_HOST", "http://127.0.0.1:8188")
CLIENT_ID = str(uuid.uuid4())


def api(path, payload=None):
    url = HOST + path
    data = None
    headers = {}
    if payload is not None:
        data = json.dumps(payload).encode()
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers)
    with urllib.request.urlopen(req, timeout=60) as r:
        body = r.read()
        return json.loads(body) if body else {}


def build_workflow(prompt, negative, width, height, steps, cfg, seed):
    return {
        "1": {
            "class_type": "UNETLoader",
            "inputs": {"unet_name": "flux-2-klein-4b.safetensors", "weight_dtype": "default"},
        },
        "2": {
            "class_type": "CLIPLoader",
            "inputs": {"clip_name": "qwen_3_4b.safetensors", "type": "flux2"},
        },
        "3": {"class_type": "VAELoader", "inputs": {"vae_name": "flux2-vae.safetensors"}},
        "4": {"class_type": "CLIPTextEncode", "inputs": {"text": prompt, "clip": ["2", 0]}},
        "5": {"class_type": "CLIPTextEncode", "inputs": {"text": negative, "clip": ["2", 0]}},
        "6": {
            "class_type": "EmptyFlux2LatentImage",
            "inputs": {"width": width, "height": height, "batch_size": 1},
        },
        "7": {
            "class_type": "Flux2Scheduler",
            "inputs": {"steps": steps, "width": width, "height": height},
        },
        "8": {"class_type": "RandomNoise", "inputs": {"noise_seed": seed}},
        "9": {"class_type": "KSamplerSelect", "inputs": {"sampler_name": "euler"}},
        "10": {
            "class_type": "CFGGuider",
            "inputs": {
                "model": ["1", 0],
                "positive": ["4", 0],
                "negative": ["5", 0],
                "cfg": cfg,
            },
        },
        "11": {
            "class_type": "SamplerCustomAdvanced",
            "inputs": {
                "noise": ["8", 0],
                "guider": ["10", 0],
                "sampler": ["9", 0],
                "sigmas": ["7", 0],
                "latent_image": ["6", 0],
            },
        },
        "12": {"class_type": "VAEDecode", "inputs": {"samples": ["11", 0], "vae": ["3", 0]}},
        "13": {
            "class_type": "SaveImage",
            "inputs": {"images": ["12", 0], "filename_prefix": "mario"},
        },
    }


def generate(prompt, negative="", width=1024, height=1024, steps=20, cfg=5.0, seed=None, prefix="mario"):
    seed = seed if seed is not None else int(time.time() * 1000) % (2**32)
    wf = build_workflow(prompt, negative, width, height, steps, cfg, seed)
    resp = api("/prompt", {"prompt": wf, "client_id": CLIENT_ID})
    pid = resp["prompt_id"]
    deadline = time.time() + 1800
    while time.time() < deadline:
        try:
            hist = api(f"/history/{pid}")
        except Exception:
            hist = {}
        if pid in hist:
            entry = hist[pid]
            imgs = []
            for node in entry.get("outputs", {}).values():
                for im in node.get("images", []):
                    imgs.append(im)
            if imgs:
                return imgs, seed
            status = entry.get("status", {})
            raise RuntimeError(f"generation finished without images: {status}")
        time.sleep(2)
    raise TimeoutError(f"timeout waiting for {pid}")


def download(img, out_path):
    q = urllib.parse.urlencode(
        {"filename": img["filename"], "subfolder": img.get("subfolder", ""), "type": img.get("type", "output")}
    )
    url = f"{HOST}/view?{q}"
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    with urllib.request.urlopen(url, timeout=120) as r, open(out_path, "wb") as f:
        f.write(r.read())
    return out_path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--prompt", required=True)
    ap.add_argument("--negative", default="")
    ap.add_argument("--width", type=int, default=1024)
    ap.add_argument("--height", type=int, default=1024)
    ap.add_argument("--steps", type=int, default=20)
    ap.add_argument("--cfg", type=float, default=5.0)
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--prefix", default="mario")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    imgs, seed = generate(
        args.prompt, args.negative, args.width, args.height, args.steps, args.cfg, args.seed, args.prefix
    )
    path = download(imgs[0], args.out)
    print(json.dumps({"path": os.path.abspath(path), "seed": seed, "image": imgs[0]}))


if __name__ == "__main__":
    main()
