import os, sys
import numpy as np
from PIL import Image
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
from process_art import key_magenta, keep_main_components

FRAME_W, FRAME_H = 64, 112
HEAD_H = 38

def fit(im):
    im = keep_main_components(key_magenta(im.convert("RGBA")))
    im = im.crop(im.getbbox())
    scale = 110 / im.height
    im = im.resize((max(1, round(im.width*scale)), 110), Image.Resampling.NEAREST)
    frame = Image.new("RGBA", (FRAME_W, FRAME_H), (0,0,0,0))
    frame.alpha_composite(im, ((FRAME_W-im.width)//2, FRAME_H-110))
    return frame

src = {}
for k in ["a","e"]:
    src[k] = fit(Image.open(os.path.join(ROOT, "art/raw", f"walkpose_{k}_raw.png")))
src["ma"] = src["a"].transpose(Image.Transpose.FLIP_LEFT_RIGHT)
src["me"] = src["e"].transpose(Image.Transpose.FLIP_LEFT_RIGHT)
# head band from a on every frame
head = src["a"].crop((0,0,FRAME_W,HEAD_H))
for k in ["ma","me"]:
    src[k].paste((0,0,0,0), (0,0,FRAME_W,HEAD_H))
    src[k].alpha_composite(head, (0,0))
order = ["a","me","ma","e"]
sheet = Image.new("RGBA",(FRAME_W*4,FRAME_H),(0,0,0,0))
for i,k in enumerate(order):
    sheet.alpha_composite(src[k],(i*FRAME_W,0))
sheet.save(os.path.join(ROOT,"art/processed/walk_v2_candidate.png"))
sheet.resize((FRAME_W*4*8,FRAME_H*8), Image.Resampling.NEAREST).save(os.path.join(ROOT,"art/captures/walk_v2_candidate_8x.png"))
for i,k in enumerate(order):
    src[k].resize((FRAME_W*8,FRAME_H*8), Image.Resampling.NEAREST).save(os.path.join(ROOT,"art/captures/walk_v2_f%d_%s_8x.png"%(i+1,k)))
print("saved", order)
