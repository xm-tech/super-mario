import os, sys
from PIL import Image
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
from process_art import key_magenta, keep_main_components
W,H = 64,112
HEAD_H = 40
YS, YE = 36, 80
XL, XCL = 0, 20
XR, XCR = 44, 64

def fit(im):
    im = keep_main_components(key_magenta(im.convert("RGBA")))
    im = im.crop(im.getbbox())
    im = im.resize((60,110), Image.Resampling.NEAREST)
    fr = Image.new("RGBA",(W,H),(0,0,0,0))
    fr.alpha_composite(im,(2,H-110))
    return fr

def swap_arms(im):
    L = im.crop((XL,YS,XCL,YE)); R = im.crop((XR,YS,XCR,YE))
    core = im.crop((XCL,YS,XR,YE))
    out = im.copy()
    out.paste((0,0,0,0),(XL,YS,XCL,YE))
    out.paste((0,0,0,0),(XR,YS,XCR,YE))
    out.paste(R,(XL,YS)); out.paste(L,(XR,YS))
    out.paste(core,(XCL,YS))
    return out

a = fit(Image.open(os.path.join(ROOT,"art/raw/walkpose_a_raw.png")))
e = fit(Image.open(os.path.join(ROOT,"art/raw/walkpose_e_raw.png")))
head = a.crop((0,0,W,HEAD_H))
def mirror(im):
    m = im.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
    m.paste((0,0,0,0),(0,0,W,HEAD_H)); m.alpha_composite(head,(0,0)); return m

frames = [swap_arms(a), swap_arms(mirror(e)), swap_arms(mirror(a)), swap_arms(e)]
sheet=Image.new("RGBA",(W*4,H),(0,0,0,0))
for i,f in enumerate(frames): sheet.alpha_composite(f,(i*W,0))
sheet.save(os.path.join(ROOT,"art/processed/walk_v6_candidate.png"))
sheet.resize((W*4*8,H*8),Image.Resampling.NEAREST).save(os.path.join(ROOT,"art/captures/walk_v6_candidate_8x.png"))
print("saved")
