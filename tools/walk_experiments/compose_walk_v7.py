import os, sys
from PIL import Image
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
from process_art import key_magenta, keep_main_components
W,H=64,112; HEAD_H=44

def fit(im):
    im=keep_main_components(key_magenta(im.convert("RGBA"))).crop(im.getbbox()) if False else keep_main_components(key_magenta(im.convert("RGBA")))
    im=im.crop(im.getbbox()).resize((60,110),Image.Resampling.NEAREST)
    fr=Image.new("RGBA",(W,H),(0,0,0,0)); fr.alpha_composite(im,(2,H-110)); return fr

a=fit(Image.open(os.path.join(ROOT,"art/raw/walkpose_a_raw.png")))
e=fit(Image.open(os.path.join(ROOT,"art/raw/walkpose_e_raw.png")))
head=a.crop((0,0,W,HEAD_H))
frames={"a":a,"e":e}
for k,src in (("ma",a),("me",e)):
    m=src.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
    m.paste((0,0,0,0),(0,0,W,HEAD_H)); m.alpha_composite(head,(0,0))
    frames[k]=m
order=["a","me","ma","e"]
sheet=Image.new("RGBA",(W*4,H),(0,0,0,0))
for i,k in enumerate(order): sheet.alpha_composite(frames[k],(i*W,0))
sheet.save(os.path.join(ROOT,"art/processed/walk_v7_candidate.png"))
sheet.resize((W*4*8,H*8),Image.Resampling.NEAREST).save(os.path.join(ROOT,"art/captures/walk_v7_candidate_8x.png"))
for i,k in enumerate(order):
    sheet.crop((i*W,0,(i+1)*W,H)).resize((W*12,H*12),Image.Resampling.NEAREST).save(os.path.join(ROOT,f"art/captures/v7_frame_{i+1}_12x.png"))
print("saved")
