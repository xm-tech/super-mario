#!/usr/bin/env python3
"""SDXL + OpenPose ControlNet + IPAdapter identity lock, 4-frame walk poses."""
import argparse, json, os, sys, time, uuid
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from controlnet_walk import upload, run, download, POSITIVE, NEGATIVE, HOST
import requests

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def build(pose_name, ref_name, seed, width, height, steps, cfg, cn_strength, ipa_weight, prefix, init_name=None, denoise=0.6):
    graph = {
        "1": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": "sd_xl_base_1.0.safetensors"}},
        "2": {"class_type": "CLIPTextEncode", "inputs": {"text": POSITIVE, "clip": ["1", 1]}},
        "3": {"class_type": "CLIPTextEncode", "inputs": {"text": NEGATIVE, "clip": ["1", 1]}},
        "4": {"class_type": "IPAdapterUnifiedLoader", "inputs": {"model": ["1", 0], "preset": "PLUS (high strength)"}},
        "5": {"class_type": "LoadImage", "inputs": {"image": ref_name}},
        "6": {"class_type": "IPAdapterAdvanced", "inputs": {
            "model": ["4", 0], "ipadapter": ["4", 1], "image": ["5", 0],
            "weight": ipa_weight, "weight_type": "linear", "combine_embeds": "concat",
            "start_at": 0.0, "end_at": 1.0, "embeds_scaling": "V only"}},
        "7": {"class_type": "ControlNetLoader", "inputs": {"control_net_name": "controlnet_union_sdxl.safetensors"}},
        "8": {"class_type": "SetUnionControlNetType", "inputs": {"control_net": ["7", 0], "type": "openpose"}},
        "9": {"class_type": "LoadImage", "inputs": {"image": pose_name}},
        "10": {"class_type": "ControlNetApplyAdvanced", "inputs": {
            "positive": ["2", 0], "negative": ["3", 0], "control_net": ["8", 0],
            "image": ["9", 0], "strength": cn_strength, "start_percent": 0.0, "end_percent": 1.0}},
        "11": {"class_type": "EmptyLatentImage", "inputs": {"width": width, "height": height, "batch_size": 1}},
        "12": {"class_type": "KSampler", "inputs": {
            "model": ["6", 0], "positive": ["10", 0], "negative": ["10", 1],
            "latent_image": ["11", 0], "seed": seed, "steps": steps, "cfg": cfg,
            "sampler_name": "dpmpp_2m", "scheduler": "karras", "denoise": denoise}},
        "13": {"class_type": "VAEDecode", "inputs": {"samples": ["12", 0], "vae": ["1", 2]}},
        "14": {"class_type": "SaveImage", "inputs": {"images": ["13", 0], "filename_prefix": prefix}},
    }
    if init_name:
        # img2img: start from a known-good frame of the same character so the
        # colours/proportions stay locked while ControlNet moves the pose.
        graph["15"] = {"class_type": "LoadImage", "inputs": {"image": init_name}}
        graph["16"] = {"class_type": "VAEEncode", "inputs": {"pixels": ["15", 0], "vae": ["1", 2]}}
        graph["12"]["inputs"]["latent_image"] = ["16", 0]
    return graph


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--poses", default="a,b,c,d")
    ap.add_argument("--seeds", default="501")
    ap.add_argument("--width", type=int, default=768)
    ap.add_argument("--height", type=int, default=768)
    ap.add_argument("--steps", type=int, default=30)
    ap.add_argument("--cfg", type=float, default=6.0)
    ap.add_argument("--cn-strength", type=float, default=1.0)
    ap.add_argument("--ipa-weight", type=float, default=0.4)
    ap.add_argument("--ref", default="art/raw/ipa_ref.png")
    ap.add_argument("--outdir", default=os.path.join(ROOT, "art/raw/cn_walk_ipa"))
    ap.add_argument("--init-dir", default="", help="dir with per-pose init frames; enables img2img")
    ap.add_argument("--init-map", default="", help="pose=file.png,... overrides init per pose")
    ap.add_argument("--denoise", type=float, default=0.6)
    args = ap.parse_args()
    ref = upload(os.path.join(ROOT, args.ref))
    names = {}
    for p in [x.strip() for x in args.poses.split(",") if x.strip()]:
        names[p] = upload(os.path.join(ROOT, f"art/raw/pose_ref/pose_{p}.png"))
    init_map = {}
    for item in [x.strip() for x in args.init_map.split(",") if x.strip()]:
        k, v = item.split("=", 1)
        init_map[k.strip()] = upload(os.path.join(ROOT, v.strip()))
    for seed in [int(s) for s in args.seeds.split(",") if s.strip()]:
        for pose in names:
            t0 = time.time()
            init_name = init_map.get(pose)
            if not init_name and args.init_dir:
                cand = os.path.join(ROOT, args.init_dir, f"{pose}_{seed}.png")
                if os.path.exists(cand):
                    init_name = upload(cand)
            wf = build(names[pose], ref, seed, args.width, args.height, args.steps, args.cfg,
                       args.cn_strength, args.ipa_weight, f"cnipa_{pose}_{seed}", init_name, args.denoise)
            imgs = run(wf)
            out = os.path.join(args.outdir, f"{pose}_{seed}.png")
            download(imgs[0], out)
            print(json.dumps({"pose": pose, "seed": seed, "path": out, "seconds": round(time.time() - t0, 1)}), flush=True)


if __name__ == "__main__":
    main()
