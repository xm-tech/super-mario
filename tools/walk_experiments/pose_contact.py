import os, sys
from PIL import Image, ImageDraw
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
from process_art import key_magenta, keep_main_components

keys = ["a","b","c","d","e","f","g","h"]
frames = []
for k in keys:
    im = Image.open(os.path.join(ROOT, "art/raw", f"walkpose_{k}_raw.png")).convert("RGBA")
    im = keep_main_components(key_magenta(im))
    im = im.crop(im.getbbox())
    scale = 100 / im.height
    im = im.resize((round(im.width*scale), 100), Image.Resampling.NEAREST)
    frame = Image.new("RGBA", (64, 112), (0,0,0,0))
    frame.alpha_composite(im, ((64-im.width)//2, 112-100))
    frames.append((k, frame))
W, H = 64*8, 112*2
sheet = Image.new("RGBA", (W, H), (30,30,40,255))
d = ImageDraw.Draw(sheet)
for i,(k,f) in enumerate(frames):
    x = (i%8)*64; y = (i//8)*112
    sheet.alpha_composite(f,(x,y))
    d.text((x+2,y+2), k, fill=(255,255,0,255))
    d.rectangle([x,y,x+63,y+111], outline=(80,80,100,255))
sheet.resize((W*5,H*5), Image.Resampling.NEAREST).save(os.path.join(ROOT,"art/captures/walk_poses_contact_5x.png"))
print("saved")
