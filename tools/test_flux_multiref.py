#!/usr/bin/env python3
import os, sys, json, time, uuid
import requests
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from controlnet_walk import upload, run, download
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOST=os.environ.get("COMFY_HOST","http://127.0.0.1:8188")

PROMPT=("Two reference images are given: the first is the exact pixel-art plumber character, "
        "the second is a colored OpenPose skeleton. Redraw the character in EXACTLY the pose shown by the "
        "skeleton, matching every limb position (which leg is straight/supporting and which knee is lifted), "
        "side view facing right, full body. Keep the same red cap, blue overalls, white gloves, brown boots, "
        "16-bit SNES pixel art, thick black outlines, flat colors, plain magenta background, no text.")
NEG="text, watermark, multiple characters, extra limbs, head turned, front view, 3d, blurry, cropped"

def build(idle, pose, seed, steps=20, cfg=4.0):
    wf={
      "1":{"class_type":"UNETLoader","inputs":{"unet_name":"flux-2-klein-4b.safetensors","weight_dtype":"default"}},
      "2":{"class_type":"CLIPLoader","inputs":{"clip_name":"qwen_3_4b.safetensors","type":"flux2"}},
      "3":{"class_type":"VAELoader","inputs":{"vae_name":"flux2-vae.safetensors"}},
      "4":{"class_type":"CLIPTextEncode","inputs":{"text":PROMPT,"clip":["2",0]}},
      "5":{"class_type":"CLIPTextEncode","inputs":{"text":NEG,"clip":["2",0]}},
      "6":{"class_type":"LoadImage","inputs":{"image":idle}},
      "7":{"class_type":"LoadImage","inputs":{"image":pose}},
      "8":{"class_type":"FluxKontextImageScale","inputs":{"image":["6",0]}},
      "9":{"class_type":"FluxKontextImageScale","inputs":{"image":["7",0]}},
      "10":{"class_type":"VAEEncode","inputs":{"pixels":["8",0],"vae":["3",0]}},
      "11":{"class_type":"VAEEncode","inputs":{"pixels":["9",0],"vae":["3",0]}},
      "12":{"class_type":"ReferenceLatent","inputs":{"conditioning":["4",0],"latent":["10",0]}},
      "13":{"class_type":"ReferenceLatent","inputs":{"conditioning":["12",0],"latent":["11",0]}},
      "14":{"class_type":"FluxKontextMultiReferenceLatentMethod","inputs":{"conditioning":["13",0],"reference_latents_method":"index"}},
      "15":{"class_type":"EmptyFlux2LatentImage","inputs":{"width":1024,"height":1024,"batch_size":1}},
      "16":{"class_type":"Flux2Scheduler","inputs":{"steps":steps,"width":1024,"height":1024}},
      "17":{"class_type":"RandomNoise","inputs":{"noise_seed":seed}},
      "18":{"class_type":"KSamplerSelect","inputs":{"sampler_name":"euler"}},
      "19":{"class_type":"CFGGuider","inputs":{"model":["1",0],"positive":["14",0],"negative":["5",0],"cfg":cfg}},
      "20":{"class_type":"SamplerCustomAdvanced","inputs":{"noise":["17",0],"guider":["19",0],"sampler":["18",0],"sigmas":["16",0],"latent_image":["15",0]}},
      "21":{"class_type":"VAEDecode","inputs":{"samples":["20",0],"vae":["3",0]}},
      "22":{"class_type":"SaveImage","inputs":{"images":["21",0],"filename_prefix":"mref"}},
    }
    return wf

if __name__=="__main__":
    pose=sys.argv[1] if len(sys.argv)>1 else "c"
    seed=int(sys.argv[2]) if len(sys.argv)>2 else 501
    idle=upload(os.path.join(ROOT,"assets/sprites/player_idle.png"))
    p=upload(os.path.join(ROOT,f"art/raw/pose_ref/pose_{pose}.png"))
    imgs=run(build(idle,p,seed))
    out=os.path.join(ROOT,f"art/raw/mref_{pose}_{seed}.png"); download(imgs[0],out)
    print("saved",out,imgs[0])
