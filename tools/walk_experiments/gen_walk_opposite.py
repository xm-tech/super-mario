import sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import comfy_gen

BASE = ("16-bit SNES pixel art game sprite, full body side view of a chubby cartoon plumber hero, red cap with white emblem, "
        "dark moustache, white gloves, blue overalls over white shirt, brown boots, thick black outlines, flat colors, "
        "clean chunky 48x96 sprite, transparent magenta background, centered, no text, no shadow, no ground. ")

PROMPTS = [
    ("p1", "Walking to the right. RIGHT leg is forward, LEFT arm is swung forward and RIGHT arm is back. Contralateral arm swing, arms clearly opposite to legs."),
    ("p2", "Walking to the right. LEFT leg is forward, RIGHT arm is swung forward and LEFT arm is back. Contralateral arm swing, arms clearly opposite to legs."),
    ("p3", "Walk cycle contact pose facing right: front foot forward, back foot behind, the opposite arm swings forward. Arm and leg on the same side never go forward together."),
    ("p4", "Side view marching to the right: left knee lifted, right arm forward, left arm back."),
    ("p5", "Side view marching to the right: right knee lifted, left arm forward, right arm back."),
    ("p6", "Natural walking pose to the right, one leg forward, the other leg back, arms swinging in opposition to the legs."),
]

for key, extra in PROMPTS:
    prompt = BASE + extra
    try:
        imgs, seed = comfy_gen.generate(prompt, seed=(101 + "p1 p2 p3 p4 p5 p6".split().index(key)), steps=10, width=512, height=512)
        path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "art", "raw", f"walkopp_{key}_raw.png")
        comfy_gen.download(imgs[0], path)
        print(json.dumps({"pose": key, "seed": seed, "path": path}), flush=True)
    except Exception as e:
        print(json.dumps({"pose": key, "error": str(e)}), flush=True)
print("OPPOSITE POSES DONE", flush=True)
