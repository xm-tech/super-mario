import os, sys
from PIL import Image
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
from process_art import key_magenta, keep_main_components
W,H = 64,112
WAIST = 66
HEAD_H = 40

def fit(im):
    im = keep_main_components(key_magenta(im.convert("RGBA")))
    im = im.crop(im.getbbox())
    im = im.resize((60,110), Image.Resampling.NEAREST)
    frame = Image.new("RGBA",(W,H),(0,0,0,0))
    frame.alpha_composite(im,(2,H-110))
    return frame

a = fit(Image.open(os.path.join(ROOT,"art/raw/walkpose_a_raw.png")))
e = fit(Image.open(os.path.join(ROOT,"art/raw/walkpose_e_raw.png")))
ma = a.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
me = e.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
head = a.crop((0,0,W,HEAD_H))
for k in (ma,me):
    k.paste((0,0,0,0),(0,0,W,HEAD_H))
    k.alpha_composite(head,(0,0))

# legs from the pose, upper body (arms/torso) from the opposite phase so arms oppose legs
def make(legs_src, upper_src):
    fr = Image.new("RGBA",(W,H),(0,0,0,0))
    fr.alpha_composite(legs_src.crop((0,WAIST,W,H)),(0,WAIST))
    fr.alpha_composite(upper_src.crop((0,0,W,WAIST)),(0,0))
    fr.paste((0,0,0,0),(0,0,W,HEAD_H))
    fr.alpha_composite(head,(0,0))
    return fr

frames = [make(a,ma), make(me,a), make(ma,a), make(e,ma)]
sheet=Image.new("RGBA",(W*4,H),(0,0,0,0))
for i,f in enumerate(frames): sheet.alpha_composite(f,(i*W,0))
sheet.save(os.path.join(ROOT,"art/processed/walk_v5_candidate.png"))
sheet.resize((W*4*8,H*8),Image.Resampling.NEAREST).save(os.path.join(ROOT,"art/captures/walk_v5_candidate_8x.png"))
print("saved")
