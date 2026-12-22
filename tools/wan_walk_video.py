#!/usr/bin/env python3
"""Generate a walk reference video with Wan 2.2 TI2V 5B (local ComfyUI).

Pipeline stage 2 of the video-based walk: side-view character image -> video.

Usage:
  python3 tools/wan_walk_video.py --image art/raw/wan_start_idle.png \
      --out art/captures/video/wan_walk.mp4 --length 33

Requires the local ComfyUI on :8188 with:
  models/diffusion_models/wan2.2_ti2v_5B_fp16.safetensors
  models/text_encoders/umt5_xxl_fp16.safetensors
  models/vae/wan2.2_vae.safetensors
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.parse
import urllib.request
import uuid

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import comfy_gen

HOST = comfy_gen.HOST
CLIENT_ID = str(uuid.uuid4())

POSITIVE = (
    "A 16-bit pixel art Mario character walking to the right in a side view, "
    "arms and legs swinging in a natural in-place walk cycle, plain white background, "
    "no floor, no shadow, crisp pixels, flat colors, consistent character design, "
    "game sprite animation, smooth loopable motion."
)
NEGATIVE = (
    "blurry, distorted, extra limbs, deformed, text, watermark, background scenery, "
    "floor, shadow, camera movement, character walking off screen, changing colors, "
    "photorealistic, multiple characters, flip, mirror, static pose."
)


def upload_image(path: str, name: str) -> str:
    data = open(path, "rb").read()
    boundary = "----WanWalk" + uuid.uuid4().hex
    body = b""
    body += (
        f'--{boundary}\r\nContent-Disposition: form-data; name="image"; filename="{name}"\r\n'
        "Content-Type: image/png\r\n\r\n"
    ).encode() + data + b"\r\n"
    body += (
        f'--{boundary}\r\nContent-Disposition: form-data; name="overwrite"\r\n\r\ntrue\r\n'
    ).encode()
    body += f"--{boundary}--\r\n".encode()
    req = urllib.request.Request(
        HOST + "/upload/image",
        data=body,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
    )
    with urllib.request.urlopen(req, timeout=180) as r:
        return json.loads(r.read())["name"]


def build_workflow(image_name: str, width: int, height: int, length: int, seed: int,
                   steps: int, cfg: float, fps: float) -> dict:
    return {
        "1": {"class_type": "UNETLoader",
              "inputs": {"unet_name": "wan2.2_ti2v_5B_fp16.safetensors",
                         "weight_dtype": "default"}},
        "2": {"class_type": "CLIPLoader",
              "inputs": {"clip_name": "umt5_xxl_fp16.safetensors", "type": "wan"}},
        "3": {"class_type": "VAELoader", "inputs": {"vae_name": "wan2.2_vae.safetensors"}},
        "4": {"class_type": "CLIPTextEncode",
              "inputs": {"text": POSITIVE, "clip": ["2", 0]}},
        "5": {"class_type": "CLIPTextEncode",
              "inputs": {"text": NEGATIVE, "clip": ["2", 0]}},
        "6": {"class_type": "LoadImage", "inputs": {"image": image_name}},
        "7": {"class_type": "Wan22ImageToVideoLatent",
              "inputs": {"vae": ["3", 0], "width": width, "height": height,
                         "length": length, "batch_size": 1, "start_image": ["6", 0]}},
        "8": {"class_type": "ModelSamplingSD3", "inputs": {"model": ["1", 0], "shift": 8.0}},
        "9": {"class_type": "KSampler",
              "inputs": {"model": ["8", 0], "seed": seed, "steps": steps, "cfg": cfg,
                         "sampler_name": "uni_pc", "scheduler": "simple",
                         "positive": ["4", 0], "negative": ["5", 0],
                         "latent_image": ["7", 0], "denoise": 1.0}},
        "10": {"class_type": "VAEDecode", "inputs": {"samples": ["9", 0], "vae": ["3", 0]}},
        "11": {"class_type": "CreateVideo", "inputs": {"images": ["10", 0], "fps": fps}},
        "12": {"class_type": "SaveVideo",
               "inputs": {"video": ["11", 0], "filename_prefix": "video/wan_walk",
                          "format": "auto"}},
    }


def find_video(entry: dict):
    for node in entry.get("outputs", {}).values():
        for key in ("video", "videos", "images", "gifs"):
            for item in node.get(key, []):
                if isinstance(item, dict) and item.get("filename", "").lower().endswith(
                    (".mp4", ".webm", ".gif", ".mkv", ".mov")
                ):
                    return item
    return None


def generate(image_path: str, out_path: str, width: int, height: int, length: int,
             seed: int, steps: int, cfg: float, fps: float, timeout: float) -> str:
    image_name = upload_image(image_path, os.path.basename(image_path))
    wf = build_workflow(image_name, width, height, length, seed, steps, cfg, fps)
    resp = comfy_gen.api("/prompt", {"prompt": wf, "client_id": CLIENT_ID})
    if "prompt_id" not in resp:
        raise RuntimeError(f"submit failed: {resp}")
    pid = resp["prompt_id"]
    print(f"submitted prompt {pid}; image={image_name}; {width}x{height} length={length}", flush=True)
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            hist = comfy_gen.api(f"/history/{pid}")
        except Exception as exc:  # transient
            print(f"history retry: {exc}", flush=True)
            hist = {}
        if pid in hist:
            entry = hist[pid]
            status = entry.get("status", {})
            if status.get("status_str") == "error":
                msgs = [m for m in status.get("messages", []) if m]
                raise RuntimeError(f"generation error: {msgs}")
            video = find_video(entry)
            if video:
                print(f"video ready: {video}", flush=True)
                comfy_gen.download(video, out_path)
                print(f"saved {out_path}", flush=True)
                return out_path
            if status.get("completed"):
                raise RuntimeError(f"completed without video: {entry.get('outputs')}")
        time.sleep(5)
    raise TimeoutError(f"timeout after {timeout}s waiting for {pid}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--image", default="art/raw/wan_start_idle.png")
    ap.add_argument("--out", default="art/captures/video/wan_walk.mp4")
    ap.add_argument("--width", type=int, default=704)
    ap.add_argument("--height", type=int, default=704)
    ap.add_argument("--length", type=int, default=33)
    ap.add_argument("--fps", type=float, default=24.0)
    ap.add_argument("--seed", type=int, default=1234567)
    ap.add_argument("--steps", type=int, default=20)
    ap.add_argument("--cfg", type=float, default=5.0)
    ap.add_argument("--timeout", type=float, default=7200.0)
    args = ap.parse_args()
    gen_args = dict(
        image_path=os.path.join(ROOT, args.image),
        out_path=os.path.join(ROOT, args.out),
        width=args.width, height=args.height, length=args.length,
        seed=args.seed, steps=args.steps, cfg=args.cfg, fps=args.fps,
        timeout=args.timeout,
    )
    generate(**gen_args)


if __name__ == "__main__":
    main()
