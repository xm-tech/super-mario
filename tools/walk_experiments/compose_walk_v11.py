import os, sys
import numpy as np
from PIL import Image
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0,os.path.join(ROOT,"tools"))
from process_art import key_magenta, keep_main_components
W,H=64,112; HEAD_H=44; CUT=68

def fit(im):
    im=keep_main_components(key_magenta(im.convert("RGBA")))
    im=im.crop(im.getbbox()).resize((60,110),Image.Resampling.LANCZOS)
    a=np.array(im); a[...,3]=(a[...,3]>128)*255
    im=Image.fromarray(a.astype(np.uint8))
    fr=Image.new("RGBA",(W,H),(0,0,0,0)); fr.alpha_composite(im,(2,H-110)); return fr

a=fit(Image.open(os.path.join(ROOT,"art/raw/walkpose_a_raw.png")))
p=fit(Image.open(os.path.join(ROOT,"art/raw/walkopp_p4_raw.png")))
ma=a.transpose(Image.Transpose.FLIP_LEFT_RIGHT); mp=p.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
head=p.crop((0,0,W,HEAD_H))
def with_head(im):
    im=im.copy(); im.paste((0,0,0,0),(0,0,W,HEAD_H)); im.alpha_composite(head,(0,0)); return im
def contact(legs, upper):
    fr=Image.new("RGBA",(W,H),(0,0,0,0))
    fr.alpha_composite(legs.crop((0,CUT,W,H)),(0,CUT))
    fr.alpha_composite(upper.crop((0,0,W,CUT)),(0,0))
    return with_head(fr)
frames=[contact(a,mp), with_head(p), contact(ma,p), with_head(mp)]
sheet=Image.new("RGBA",(W*4,H),(0,0,0,0))
for i,f in enumerate(frames): sheet.alpha_composite(f,(i*W,0))
sheet.save(os.path.join(ROOT,"art/processed/walk_v11_candidate.png"))
sheet.resize((W*4*8,H*8),Image.Resampling.NEAREST).save(os.path.join(ROOT,"art/captures/walk_v11_candidate_8x.png"))
print("saved")
