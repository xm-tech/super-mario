import os, sys
from PIL import Image
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
from process_art import key_magenta, keep_main_components
W,H = 64,112
HEAD_H = 40

def fit(im):
    im = keep_main_components(key_magenta(im.convert("RGBA")))
    im = im.crop(im.getbbox())
    # non-uniform fit into 60x110 so extended arms are not cropped
    im = im.resize((60,110), Image.Resampling.LANCZOS)
    frame = Image.new("RGBA",(W,H),(0,0,0,0))
    frame.alpha_composite(im,(2,H-110))
    return frame

raw = {k: fit(Image.open(os.path.join(ROOT,"art/raw",f"walkpose_{k}_raw.png"))) for k in ["a","e"]}
frames = {"a": raw["a"], "e": raw["e"]}
frames["ma"] = raw["a"].transpose(Image.Transpose.FLIP_LEFT_RIGHT)
frames["me"] = raw["e"].transpose(Image.Transpose.FLIP_LEFT_RIGHT)
head = raw["a"].crop((0,0,W,HEAD_H))
for k in ["ma","me"]:
    frames[k].paste((0,0,0,0),(0,0,W,HEAD_H))
    frames[k].alpha_composite(head,(0,0))
order=["a","me","ma","e"]
sheet=Image.new("RGBA",(W*4,H),(0,0,0,0))
for i,k in enumerate(order): sheet.alpha_composite(frames[k],(i*W,0))
sheet.save(os.path.join(ROOT,"art/processed/walk_v4_candidate.png"))
sheet.resize((W*4*8,H*8),Image.Resampling.NEAREST).save(os.path.join(ROOT,"art/captures/walk_v4_candidate_8x.png"))
print("saved")
