import os, sys
import numpy as np
from PIL import Image
from scipy import ndimage
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0,os.path.join(ROOT,"tools"))
from process_art import key_magenta, keep_main_components
W,H=64,112; HEAD_H=44

def fit(im):
    im=keep_main_components(key_magenta(im.convert("RGBA"))).crop(im.getbbox())
    im=im.resize((60,110),Image.Resampling.LANCZOS)
    fr=Image.new("RGBA",(W,H),(0,0,0,0)); fr.alpha_composite(im,(2,H-110)); return fr

def fix_boots(im):
    a=np.array(im).astype(np.int16)
    r,g,b,al=a[...,0],a[...,1],a[...,2],a[...,3]
    mask=(al>128)&(r>80)&(r<200)&(g>40)&(g<140)&(b<100)&(r>g)
    lab,n=ndimage.label(mask)
    for i in range(1,n+1):
        ys,xs=np.where(lab==i)
        if len(ys)<20: continue
        y0,y1,x0,x1=ys.min(),ys.max(),xs.min(),xs.max()
        if y1<H-30: continue
        yb=max(y0,y1-14)
        sub=im.crop((x0,yb,x1+1,y1+1)).transpose(Image.Transpose.FLIP_LEFT_RIGHT)
        im.paste(sub,(x0,yb))
    return im

a=fit(Image.open(os.path.join(ROOT,"art/raw/walkpose_a_raw.png")))
e=fit(Image.open(os.path.join(ROOT,"art/raw/walkpose_e_raw.png")))
head=a.crop((0,0,W,HEAD_H))
frames={"a":a,"e":e}
for k,src in (("ma",a),("me",e)):
    m=src.transpose(Image.Transpose.FLIP_LEFT_RIGHT); frames[k]=m
for k in frames:
    frames[k].paste((0,0,0,0),(0,0,W,HEAD_H)); frames[k].alpha_composite(head,(0,0))
frames["ma"]=fix_boots(frames["ma"]); frames["me"]=fix_boots(frames["me"]); frames["e"]=fix_boots(frames["e"])
order=["a","me","ma","e"]
sheet=Image.new("RGBA",(W*4,H),(0,0,0,0))
for i,k in enumerate(order): sheet.alpha_composite(frames[k],(i*W,0))
sheet.save(os.path.join(ROOT,"art/processed/walk_v8_candidate.png"))
sheet.resize((W*4*8,H*8),Image.Resampling.NEAREST).save(os.path.join(ROOT,"art/captures/walk_v8_candidate_8x.png"))
print("saved")
