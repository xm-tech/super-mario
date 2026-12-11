"""Render a 2-second side-view walk reference video with Blender 5.

The skeleton is deliberately made from flat-coloured joint spheres and thin
bone cylinders so the video can be decoded and tracked by colour after export.
Motion is a foot-planted two-step IK walk in the XZ plane.
"""
import math
import os
import json

import bpy
from mathutils import Vector

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FRAME_DIR = os.path.join(ROOT, "art/raw/walk_video/frames")
META = os.path.join(ROOT, "art/raw/walk_video/skeleton.json")
FPS = 24
FRAMES = 48

# distinct colours so each joint can be tracked independently
JOINT_COLORS = {
    "pelvis": (1.0, 1.0, 0.0),
    "neck": (1.0, 1.0, 1.0),
    "head": (0.85, 0.85, 0.85),
    "hipL": (1.0, 0.0, 1.0),
    "hipR": (1.0, 0.45, 0.85),
    "kneeL": (1.0, 0.5, 0.0),
    "kneeR": (0.75, 0.35, 0.0),
    "ankleL": (1.0, 0.0, 0.0),
    "ankleR": (0.55, 0.0, 0.0),
    "shoulderL": (0.0, 1.0, 1.0),
    "shoulderR": (0.0, 0.6, 1.0),
    "elbowL": (0.0, 1.0, 0.0),
    "elbowR": (0.0, 0.55, 0.1),
    "wristL": (0.2, 0.35, 1.0),
    "wristR": (0.6, 0.2, 1.0),
}


def clamp(v, lo, hi):
    return max(lo, min(hi, v))


def ik(a, b, l1, l2, forward):
    """Two-bone IK in 2D; `forward` picks the sign of the elbow/knee."""
    dx, dz = b[0] - a[0], b[1] - a[1]
    d = clamp(math.hypot(dx, dz), abs(l1 - l2) + 1e-4, l1 + l2 - 1e-4)
    ang = math.atan2(dz, dx)
    cosa = clamp((l1 * l1 + d * d - l2 * l2) / (2 * l1 * d), -1.0, 1.0)
    base = math.acos(cosa)
    # choose the side of the line a->b matching `forward` in +x
    c1 = (a[0] + l1 * math.cos(ang + base), a[1] + l1 * math.sin(ang + base))
    c2 = (a[0] + l1 * math.cos(ang - base), a[1] + l1 * math.sin(ang - base))
    return c1 if (c1[0] - c2[0]) * forward >= 0 else c2


def ik_choose(a, b, l1, l2, mode):
    """mode 'forward' -> larger x; 'below' -> smaller z."""
    dx, dz = b[0] - a[0], b[1] - a[1]
    d = clamp(math.hypot(dx, dz), abs(l1 - l2) + 1e-4, l1 + l2 - 1e-4)
    ang = math.atan2(dz, dx)
    cosa = clamp((l1 * l1 + d * d - l2 * l2) / (2 * l1 * d), -1.0, 1.0)
    base = math.acos(cosa)
    c1 = (a[0] + l1 * math.cos(ang + base), a[1] + l1 * math.sin(ang + base))
    c2 = (a[0] + l1 * math.cos(ang - base), a[1] + l1 * math.sin(ang - base))
    if mode == "forward":
        return c1 if c1[0] >= c2[0] else c2
    return c1 if c1[1] <= c2[1] else c2


def foot_target(phase):
    """Walk cycle: 58% planted (moves backwards), 42% swing (lifts)."""
    stance = 0.58
    if phase < stance:
        u = phase / stance
        return 0.30 - 0.60 * u, 0.055
    u = (phase - stance) / (1.0 - stance)
    return -0.30 + 0.60 * u, 0.055 + 0.16 * math.sin(math.pi * u)


def pose(p):
    """Return joint positions for phase p in [0,1). Right leg leads at p=0."""
    bob = 0.018 * math.cos(4 * math.pi * p + math.pi)
    pelvis = (0.0, 0.95 + bob)
    neck = (0.01, 1.35 + bob)
    head = (0.025, 1.47 + bob)
    hip_l = (-0.055, 0.93 + bob)
    hip_r = (0.055, 0.93 + bob)
    sh_l = (-0.075, 1.29 + bob)
    sh_r = (0.085, 1.29 + bob)

    # legs: right phase p, left phase p+0.5
    axr, azr = foot_target(p)
    axl, azl = foot_target((p + 0.5) % 1.0)
    ank_r = (axr, azr)
    ank_l = (axl, azl)
    knee_r = ik_choose(hip_r, ank_r, 0.44, 0.44, "forward")
    knee_l = ik_choose(hip_l, ank_l, 0.44, 0.44, "forward")

    # arms swing opposite the same-side leg
    wr = (-0.22 * math.cos(2 * math.pi * p), 1.03 + bob)
    wl = (0.22 * math.cos(2 * math.pi * p), 1.03 + bob)
    elb_r = ik_choose(sh_r, wr, 0.31, 0.30, "below")
    elb_l = ik_choose(sh_l, wl, 0.31, 0.30, "below")

    return {
        "pelvis": pelvis, "neck": neck, "head": head,
        "hipL": hip_l, "hipR": hip_r,
        "kneeL": knee_l, "kneeR": knee_r,
        "ankleL": ank_l, "ankleR": ank_r,
        "shoulderL": sh_l, "shoulderR": sh_r,
        "elbowL": elb_l, "elbowR": elb_r,
        "wristL": wl, "wristR": wr,
    }


BONES = [
    ("pelvis", "neck"), ("pelvis", "hipL"), ("pelvis", "hipR"),
    ("hipL", "kneeL"), ("kneeL", "ankleL"),
    ("hipR", "kneeR"), ("kneeR", "ankleR"),
    ("neck", "shoulderL"), ("neck", "shoulderR"),
    ("shoulderL", "elbowL"), ("elbowL", "wristL"),
    ("shoulderR", "elbowR"), ("elbowR", "wristR"),
    ("neck", "head"),
]


def material(name, rgb):
    m = bpy.data.materials.new(name)
    m.diffuse_color = (*rgb, 1.0)
    m.use_nodes = False
    return m


def add_sphere(name, rgb, radius):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=16, ring_count=10, radius=radius, location=(0, 0, 0))
    ob = bpy.context.object
    ob.name = name
    ob.data.materials.append(material(name + "_mat", rgb))
    return ob


def add_bone(name, rgb, radius=0.013):
    bpy.ops.mesh.primitive_cylinder_add(vertices=12, radius=radius, depth=1.0, location=(0, 0, 0))
    ob = bpy.context.object
    ob.name = name
    ob.data.materials.append(material(name + "_mat", rgb))
    ob.rotation_mode = "QUATERNION"
    return ob


def place_bone(ob, a, b):
    a3 = Vector((a[0], 0.0, a[1]))
    b3 = Vector((b[0], 0.0, b[1]))
    vec = b3 - a3
    ob.location = (a3 + b3) * 0.5
    ob.rotation_quaternion = Vector((0, 0, 1)).rotation_difference(vec.normalized())
    ob.scale = (1.0, 1.0, max(vec.length, 1e-3))


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_WORKBENCH"
    scene.display.shading.light = "FLAT"
    scene.display.shading.color_type = "MATERIAL"
    scene.display.shading.background_type = "VIEWPORT"
    scene.display.shading.background_color = (0.02, 0.02, 0.05)
    scene.render.resolution_x = 512
    scene.render.resolution_y = 512
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.fps = FPS
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.look = "None"
    scene.display.render_aa = "OFF"

    cam_data = bpy.data.cameras.new("Cam")
    cam_data.type = "ORTHO"
    cam_data.ortho_scale = 2.15
    cam = bpy.data.objects.new("Cam", cam_data)
    scene.collection.objects.link(cam)
    cam.location = (0.0, -8.0, 1.05)
    cam.rotation_euler = (math.pi / 2, 0, 0)
    scene.camera = cam

    joints = {}
    for name, rgb in JOINT_COLORS.items():
        joints[name] = add_sphere("J_" + name, rgb, 0.035 if name not in ("neck", "pelvis") else 0.028)
    bones = {}
    for a, b in BONES:
        bones[(a, b)] = add_bone("B_%s_%s" % (a, b), (0.22, 0.22, 0.26))

    os.makedirs(FRAME_DIR, exist_ok=True)
    meta = {"fps": FPS, "frames": FRAMES, "joints": list(JOINT_COLORS), "poses": []}
    for frame in range(FRAMES):
        p = (frame % 24) / 24.0
        pos = pose(p)
        meta["poses"].append({k: [round(v[0], 5), round(v[1], 5)] for k, v in pos.items()})
        for name, ob in joints.items():
            ob.location = (pos[name][0], 0.0, pos[name][1])
            ob.keyframe_insert("location", frame=frame + 1)
        for (a, b), ob in bones.items():
            place_bone(ob, pos[a], pos[b])
            ob.keyframe_insert("location", frame=frame + 1)
            ob.keyframe_insert("rotation_quaternion", frame=frame + 1)
            ob.keyframe_insert("scale", frame=frame + 1)

    for f in range(1, FRAMES + 1):
        scene.frame_set(f)
        scene.render.filepath = os.path.join(FRAME_DIR, "ref_%04d.png" % (f - 1))
        bpy.ops.render.render(write_still=True)

    os.makedirs(os.path.dirname(META), exist_ok=True)
    with open(META, "w") as fh:
        json.dump(meta, fh, indent=1)
    print("BLENDER WALK REF DONE", FRAMES)


if __name__ == "__main__":
    main()
