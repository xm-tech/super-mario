import sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import comfy_gen
BASE = ("16-bit SNES pixel art game sprite, full body side view of a chubby cartoon plumber hero, red cap with white emblem, "
        "dark moustache, white gloves, blue overalls over white shirt, brown boots, thick black outlines, flat colors, "
        "clean chunky 48x96 sprite, transparent magenta background, centered, no text, no shadow, no ground. ")
PROMPTS = [
 ("c1", "Walking to the right, RIGHT boot forward on the ground and LEFT boot back, LEFT arm swung forward, RIGHT arm swung back. Contralateral swing."),
 ("c2", "Walking to the right, LEFT boot forward on the ground and RIGHT boot back, RIGHT arm swung forward, LEFT arm swung back. Contralateral swing."),
 ("c3", "Walking stride facing right, right leg forward, left arm forward, right arm behind the body, both feet on the ground."),
 ("c4", "Walking stride facing right, left leg forward, right arm forward, left arm behind the body, both feet on the ground."),
]
for key, extra in PROMPTS:
    try:
        imgs, seed = comfy_gen.generate(BASE + extra, seed=(201 + "c1 c2 c3 c4".split().index(key)), steps=10, width=512, height=512)
        path=os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),"art","raw",f"walkcontact_{key}_raw.png")
        comfy_gen.download(imgs[0], path)
        print(json.dumps({"pose":key,"seed":seed,"path":path}), flush=True)
    except Exception as e:
        print(json.dumps({"pose":key,"error":str(e)}), flush=True)
print("CONTACTS DONE", flush=True)
