import os, sys
from PIL import Image
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
from process_art import key_magenta, keep_main_components

W,H = 64,112
WAIST = 68
HEAD_H = 40

def fit(im):
    im = keep_main_components(key_magenta(im.convert("RGBA")))
    im = im.crop(im.getbbox())
    scale = 110 / im.height
    im = im.resize((max(1, round(im.width*scale)), 110), Image.Resampling.NEAREST)
    if im.width > W:
        left = (im.width - W)//2
        im = im.crop((left, 0, left+W, im.height))
    frame = Image.new("RGBA", (W,H), (0,0,0,0))
    frame.alpha_composite(im, ((W-im.width)//2, H-110))
    return frame

raw = {k: fit(Image.open(os.path.join(ROOT, "art/raw", f"walkpose_{k}_raw.png"))) for k in ["a","e"]}

# original walk frame facing right
ow = Image.open(os.path.join(ROOT,"assets/sprites/player_walk.png")).convert("RGBA").crop((0,0,64,112))
orig = ow.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
orig_m = orig.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
orig_m.paste(orig.crop((0,0,W,HEAD_H)), (0,0))

def legs(pose, mirror=False):
    low = pose.crop((0,WAIST,W,H))
    if mirror:
        low = low.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
    return low

def make(upper, pose, mirror_legs=False):
    fr = Image.new("RGBA",(W,H),(0,0,0,0))
    fr.alpha_composite(legs(pose, mirror_legs),(0,WAIST))
    fr.alpha_composite(upper.crop((0,0,W,WAIST)),(0,0))
    return fr

frames = {
    "1": make(orig, raw["a"]),
    "2": make(orig_m, raw["e"], True),
    "3": make(orig_m, raw["a"], True),
    "4": make(orig, raw["e"]),
}
order=["1","2","3","4"]
sheet=Image.new("RGBA",(W*4,H),(0,0,0,0))
for i,k in enumerate(order):
    sheet.alpha_composite(frames[k],(i*W,0))
sheet.save(os.path.join(ROOT,"art/processed/walk_v3_candidate.png"))
sheet.resize((W*4*8,H*8), Image.Resampling.NEAREST).save(os.path.join(ROOT,"art/captures/walk_v3_candidate_8x.png"))
print("saved")
