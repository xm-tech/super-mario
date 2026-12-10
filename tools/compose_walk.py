import os, sys
import numpy as np
from PIL import Image
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0,os.path.join(ROOT,"tools"))
from process_art import key_magenta, keep_main_components
W,H=64,112; HEAD_H=44

def fit(im):
    im=keep_main_components(key_magenta(im.convert("RGBA")))
    im=im.crop(im.getbbox())
    im=im.resize((60,110),Image.Resampling.LANCZOS)
    a=np.array(im); a[...,3]=(a[...,3]>128)*255
    im=Image.fromarray(a.astype(np.uint8))
    fr=Image.new("RGBA",(W,H),(0,0,0,0)); fr.alpha_composite(im,(2,H-110)); return fr

a=fit(Image.open(os.path.join(ROOT,"art/raw/walkpose_a_raw.png")))
e=fit(Image.open(os.path.join(ROOT,"art/raw/walkpose_e_raw.png")))
head=a.crop((0,0,W,HEAD_H))
frames={"a":a,"e":e}
for k,src in (("ma",a),("me",e)):
    m=src.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
    m.paste((0,0,0,0),(0,0,W,HEAD_H)); m.alpha_composite(head,(0,0)); frames[k]=m
order=["a","me","ma","e"]
sheet=Image.new("RGBA",(W*4,H),(0,0,0,0))
for k in ("ma","me"):
    frames[k].paste((0,0,0,0),(0,40,19,50))
for i,k in enumerate(order): sheet.alpha_composite(frames[k],(i*W,0))
sheet.save(os.path.join(ROOT,"art/processed/walk_v12_candidate.png"))
sheet.resize((W*4*8,H*8),Image.Resampling.NEAREST).save(os.path.join(ROOT,"art/captures/walk_v12_candidate_8x.png"))
print("saved")
