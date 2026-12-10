#!/usr/bin/env python3
"""Generate walk poses with SDXL + OpenPose ControlNet.

Usage:
  python3 tools/controlnet_walk.py --poses a,b,c,d --seeds 11,22,33
Outputs: art/raw/cn_walk/<pose>_<seed>.png
Requires ComfyUI on :8188 with sd_xl_base_1.0.safetensors and
controlnet_openpose_sdxl.safetensors in the models folders.
"""
import argparse
import json
import os
import time
import uuid

import requests

HOST = os.environ.get("COMFY_HOST", "http://127.0.0.1:8188")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
POSITIVE = (
    "16-bit SNES pixel art sprite, full body side view of a cheerful plumber character walking to the right, "
    "red cap with a red top, blue denim overalls covering both legs down to the boots, white gloves, brown boots, thick black outlines, "
    "flat vibrant colors, plain solid pure magenta background (#FF00FF), clean crisp pixels, "
    "no white outline, retro platformer, no text"
)
NEGATIVE = (
    "backpack, bag, box, satchel, white outline, dithering, pixel noise, gradient background, "
    "purple background, looking left, facing left, front view, back view, multiple characters, "
    "extra limbs, extra arms, extra legs, deformed hands, long neck, realistic, 3d render, "
    "white hat, white cap top, white pants, bare legs, shorts, one white leg, hammer, mallet, tool, wrench, staff, weapon, holding object, blurry, cropped, out of frame, text, watermark"
)


def upload(path: str) -> str:
    with open(path, "rb") as f:
        r = requests.post(
            f"{HOST}/upload/image",
            files={"image": (os.path.basename(path), f, "image/png")},
            data={"overwrite": "true"},
            timeout=60,
        )
    r.raise_for_status()
    return r.json()["name"]


def build(pose_name: str, seed: int, width: int, height: int, steps: int, cfg: float,
          cn_strength: float, ckpt: str, cn: str, prefix: str):
    return {
        "1": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": ckpt}},
        "2": {"class_type": "CLIPTextEncode", "inputs": {"text": POSITIVE, "clip": ["1", 1]}},
        "3": {"class_type": "CLIPTextEncode", "inputs": {"text": NEGATIVE, "clip": ["1", 1]}},
        "4": {"class_type": "ControlNetLoader", "inputs": {"control_net_name": cn}},
        "4b": {"class_type": "SetUnionControlNetType", "inputs": {"control_net": ["4", 0], "type": "openpose"}},
        "5": {"class_type": "LoadImage", "inputs": {"image": pose_name}},
        "6": {
            "class_type": "ControlNetApplyAdvanced",
            "inputs": {
                "positive": ["2", 0], "negative": ["3", 0], "control_net": ["4b", 0],
                "image": ["5", 0], "strength": cn_strength,
                "start_percent": 0.0, "end_percent": 1.0,
            },
        },
        "7": {"class_type": "EmptyLatentImage", "inputs": {"width": width, "height": height, "batch_size": 1}},
        "8": {
            "class_type": "KSampler",
            "inputs": {
                "model": ["1", 0], "positive": ["6", 0], "negative": ["6", 1],
                "latent_image": ["7", 0], "seed": seed, "steps": steps, "cfg": cfg,
                "sampler_name": "dpmpp_2m", "scheduler": "karras", "denoise": 1.0,
            },
        },
        "9": {"class_type": "VAEDecode", "inputs": {"samples": ["8", 0], "vae": ["1", 2]}},
        "10": {"class_type": "SaveImage", "inputs": {"images": ["9", 0], "filename_prefix": prefix}},
    }


def run(workflow: dict, timeout: float = 1800) -> list:
    r = requests.post(f"{HOST}/prompt", json={"prompt": workflow, "client_id": str(uuid.uuid4())}, timeout=60)
    r.raise_for_status()
    pid = r.json()["prompt_id"]
    deadline = time.time() + timeout
    while time.time() < deadline:
        h = requests.get(f"{HOST}/history/{pid}", timeout=30).json()
        if pid in h:
            entry = h[pid]
            if entry.get("status", {}).get("status_str") == "error":
                raise RuntimeError(json.dumps(entry.get("status"))[:800])
            imgs = [im for node in entry.get("outputs", {}).values() for im in node.get("images", [])]
            if imgs:
                return imgs
        time.sleep(2)
    raise TimeoutError(pid)


def download(img: dict, out: str) -> str:
    r = requests.get(
        f"{HOST}/view",
        params={"filename": img["filename"], "subfolder": img.get("subfolder", ""), "type": img.get("type", "output")},
        timeout=120,
    )
    r.raise_for_status()
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "wb") as f:
        f.write(r.content)
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--poses", default="a,b,c,d")
    ap.add_argument("--seeds", default="11,22,33")
    ap.add_argument("--width", type=int, default=768)
    ap.add_argument("--height", type=int, default=768)
    ap.add_argument("--steps", type=int, default=30)
    ap.add_argument("--cfg", type=float, default=6.5)
    ap.add_argument("--cn-strength", type=float, default=0.85)
    ap.add_argument("--ckpt", default="sd_xl_base_1.0.safetensors")
    ap.add_argument("--controlnet", default="controlnet_union_sdxl.safetensors")
    ap.add_argument("--outdir", default=os.path.join(ROOT, "art/raw/cn_walk"))
    args = ap.parse_args()
    seeds = [int(s) for s in args.seeds.split(",") if s.strip()]
    poses = [p.strip() for p in args.poses.split(",") if p.strip()]
    names = {}
    for pose in poses:
        src = os.path.join(ROOT, f"art/raw/pose_ref/pose_{pose}.png")
        names[pose] = upload(src)
    # Seed is the outer loop so one seed gives a consistent character across poses.
    for seed in seeds:
        for pose in poses:
            name = names[pose]
            prefix = f"cnwalk_{pose}_{seed}"
            wf = build(name, seed, args.width, args.height, args.steps, args.cfg,
                       args.cn_strength, args.ckpt, args.controlnet, prefix)
            t0 = time.time()
            imgs = run(wf)
            out = os.path.join(args.outdir, f"{pose}_{seed}.png")
            download(imgs[0], out)
            print(json.dumps({"pose": pose, "seed": seed, "path": out, "seconds": round(time.time() - t0, 1)}), flush=True)


if __name__ == "__main__":
    main()
