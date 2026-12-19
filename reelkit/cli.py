"""Command line for reel-maker."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import tempfile

from PIL import Image, ImageDraw

from . import render as R
from . import storyboard as SB
from . import text as T
from .engines import generate_motion

PRESETS = {"fast": ("720x1280", 30, "veryfast", 26),
           "hd": ("1080x1920", 30, "medium", 23)}


def _cfg(args, project) -> dict:
    mode = "hd" if args.hd else ("fast" if args.fast else None)
    if mode:
        size, fps, preset, crf = PRESETS[mode]
        w, h = [int(x) for x in size.split("x")]
    else:
        w, h = project.get("size", [1080, 1920])
        fps = int(project.get("fps", 30))
        preset = args.preset or "veryfast"
        crf = args.crf or 23
    return {"w": int(w), "h": int(h), "fps": fps,
            "preset": args.preset or preset, "crf": int(args.crf or crf)}


def _abs(base: str, p: str) -> str:
    return p if os.path.isabs(p) else os.path.normpath(os.path.join(base, p))


def build(args) -> int:
    R.need_ffmpeg()
    note = T.shaping_note()
    if note:
        print(note)

    pj = args.project
    if os.path.isdir(pj):
        pj = os.path.join(pj, "project.json")
    if not os.path.exists(pj):
        print(f"مش لاقي ملف المشروع: {pj}\nاعمل مشروع الأول: "
              f"python reel.py new --photo صورة.jpg --idea \"الفكرة\"")
        return 2
    base = os.path.dirname(os.path.abspath(pj))
    with open(pj, encoding="utf-8") as f:
        project = json.load(f)
    cfg = _cfg(args, project)
    work = tempfile.mkdtemp(prefix="reel-")
    print(f"الشغل في: {cfg['w']}x{cfg['h']} • {cfg['fps']} فريم/ثانية")

    # resolve sources: a real clip wins over the still when it exists
    scenes = project["scenes"]
    for i, s in enumerate(scenes, 1):
        clip = s.get("clip")
        clip_path = _abs(base, clip) if clip else None
        still = _abs(base, s["source"]) if s.get("source") else None
        if clip_path and os.path.exists(clip_path):
            s["_src"], s["_kind"] = clip_path, "clip"
            if not s.get("duration"):
                s["duration"] = R.duration_of(clip_path)
        elif still and os.path.exists(still):
            s["_src"], s["_kind"] = still, "image"
            s["duration"] = float(s.get("duration") or 2.5)
        elif args.engine == "api":
            s["_src"] = generate_motion(s, still, os.path.join(work, f"gen{i}.mp4"), cfg)
            s["_kind"] = "clip"
        else:
            print(f"مشهد {i}: مش لاقي لا صورة ولا مقطع ({s.get('source')}). "
                  f"لو عايز حركة حقيقية، ولّد المقطع وحطه في {s.get('clip')}.")
            return 2
        s["source"] = s.pop("_src")
        s["kind"] = s.pop("_kind")

    # captions -> transparent pngs
    for i, s in enumerate(scenes, 1):
        for j, c in enumerate(s.get("captions") or []):
            png = os.path.join(work, f"cap_{i:02d}_{j}.png")
            T.render_caption(
                c["text"], png, width=cfg["w"],
                style=c.get("style", "burst"), size=int(c.get("size", 110)),
                color=c.get("color", "#FFD400"), stroke=c.get("stroke", "#111111"),
                fill_bg=c.get("bg", "#E11D48"), font=c.get("font", "black"),
                rotate=float(c.get("rotate", -5)), max_width=float(c.get("max_width", 0.84)),
            )
            c["_png"] = png

    parts, events, t = [], [], 0.0
    for i, s in enumerate(scenes, 1):
        print(f"مشهد {i}/{len(scenes)} …", flush=True)
        parts.append(R.render_scene(s, i, work, cfg))
        if s.get("sfx"):
            events.append({"kind": s["sfx"], "at": t,
                           "volume": float(s.get("sfx_volume", 0.9))})
        t += float(s["duration"])

    joined = os.path.join(work, "joined.mp4")
    R.concat(parts, joined, work)
    project["_sfx_events"] = events
    if project.get("music", {}).get("file"):
        project["music"]["file"] = _abs(base, project["music"]["file"])

    out = args.out or os.path.join(base, "out", f"{project.get('title', 'reel')}.mp4")
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    R.add_audio(joined, project, out, work)
    shutil.rmtree(work, ignore_errors=True)
    print(f"خلص: {out}  ({R.duration_of(out):.1f} ثانية)")
    return 0


def new(args) -> int:
    photo = args.photo
    if not os.path.exists(photo):
        print(f"مش لاقي الصورة: {photo}")
        return 2
    project = SB.plan(photo, args.idea, scenes=args.scenes, total_seconds=args.seconds)
    folder = args.out or os.path.join("projects", args.name or "reel")
    path = SB.save(project, folder, photo)
    print(f"اتعمل المشروع: {path}")
    print(f"البرومبتات: {os.path.join(folder, 'flow_prompts.md')}")
    print(f"دلوقتي: python reel.py build {folder}")
    return 0


def plan(args) -> int:
    """Regenerate flow_prompts.md after editing project.json by hand."""
    pj = args.project
    if os.path.isdir(pj):
        pj = os.path.join(pj, "project.json")
    with open(pj, encoding="utf-8") as f:
        project = json.load(f)
    out = os.path.join(os.path.dirname(os.path.abspath(pj)), "flow_prompts.md")
    with open(out, "w", encoding="utf-8") as f:
        f.write(SB.flow_prompts(project))
    print(f"اتحدّث: {out}")
    return 0


def check(_args) -> int:
    ok = True
    print(f"python: {sys.version.split()[0]}")
    try:
        import PIL
        print(f"pillow: {PIL.__version__}")
    except Exception as e:  # pragma: no cover
        print(f"pillow: مش موجود ({e})"); ok = False
    note = T.shaping_note()
    print("تشكيل العربي: " + ("تمام" if not note else note))
    if note:
        ok = False
    for name in ("ffmpeg", "ffprobe"):
        p = shutil.which(name)
        print(f"{name}: {p or 'مش موجود'}")
        ok = not (p is None) and ok
    for k in T.FONTS:
        print(f"خط {k}: {'تمام' if os.path.exists(T.FONTS[k]) else 'ناقص'}")
    print("كله تمام ✅" if ok else "فيه حاجة ناقصة ❌ (شوف الرسائل فوق)")
    return 0 if ok else 1


def _demo_frames(folder: str, w=1080, h=1920) -> list:
    """Draw simple frames so the demo runs with zero assets."""
    os.makedirs(folder, exist_ok=True)
    paths = []
    skies = [("#1e3a8a", "#f59e0b"), ("#0f766e", "#facc15"),
             ("#7c2d12", "#fbbf24"), ("#1e293b", "#f97316"),
             ("#312e81", "#f472b6")]
    for i, (a, b) in enumerate(skies, 1):
        img = Image.new("RGB", (w, h), a)
        d = ImageDraw.Draw(img)
        for y in range(h):
            p = y / h
            d.line([(0, y), (w, y)], fill=tuple(int(int(a[k:k + 2], 16) * (1 - p) +
                                                 int(b[k:k + 2], 16) * p) for k in (1, 3, 5)))
        d.ellipse([w * 0.55, h * 0.18, w * 0.85, h * 0.30], fill="#fde68a")
        d.rectangle([0, int(h * 0.72), w, h], fill="#3f2d1b")
        for k in range(6):
            x = int(w * (0.08 + k * 0.15))
            d.ellipse([x, int(h * 0.60), x + int(w * 0.12), int(h * 0.70)], fill="#a16207")
        p = os.path.join(folder, f"demo{i}.png")
        img.save(p)
        paths.append(p)
    return paths


def demo(args) -> int:
    folder = args.out or os.path.join("projects", "demo")
    frames = _demo_frames(os.path.join(folder, "images"))
    project = {
        "title": "تجربة reel-maker",
        "size": [1080, 1920], "fps": 30,
        "music": {"auto": True, "bpm": 120, "volume": 0.28},
        "scenes": [],
    }
    caps = ["البداية", "شدّ", "بوووم", "يا نهار", "آخر لفة"]
    moves = ["zoom_in", "pan_right", "punch_in", "shake", "punch_out"]
    for i in range(5):
        project["scenes"].append({
            "name": f"demo{i+1}",
            "source": f"images/demo{i+1}.png",
            "duration": [2.6, 2.6, 1.5, 2.4, 2.2][i],
            "move": moves[i],
            "flash": i == 2,
            "sfx": ["whoosh", "whoosh", "boom", "thud", "cluck"][i],
            "captions": [{"text": caps[i], "start": 0.15,
                          "end": [2.45, 2.45, 1.35, 2.25, 2.05][i],
                          "style": ["outline", "banner", "burst", "burst", "banner"][i],
                          "size": [92, 92, 120, 118, 92][i],
                          "y": [0.30, 0.28, 0.38, 0.44, 0.34][i],
                          "rotate": -6 if i % 2 == 0 else 5}],
        })
    os.makedirs(folder, exist_ok=True)
    pj = os.path.join(folder, "project.json")
    with open(pj, "w", encoding="utf-8") as f:
        json.dump(project, f, ensure_ascii=False, indent=2)
    with open(os.path.join(folder, "flow_prompts.md"), "w", encoding="utf-8") as f:
        f.write(SB.flow_prompts(project))
    args.project = pj
    return build(args)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        prog="reel.py",
        description="مولّد فيديوهات رأسية ٩:١٦ من صورة وفكرة: حركة كاميرا، "
                    "ستامبات عربية، مزيكا ومؤثرات.")
    sub = ap.add_subparsers(dest="cmd", required=True)

    n = sub.add_parser("new", help="مشروع جديد من صورة + فكرة")
    n.add_argument("--photo", required=True)
    n.add_argument("--idea", required=True)
    n.add_argument("--scenes", type=int, default=5)
    n.add_argument("--seconds", type=float, default=None)
    n.add_argument("--name", default=None)
    n.add_argument("--out", default=None)
    n.set_defaults(func=new)

    b = sub.add_parser("build", help="ابني الفيديو")
    b.add_argument("project")
    b.add_argument("-o", "--out", default=None)
    b.add_argument("--fast", action="store_true", help="720x1280 للأجهزة الضعيفة")
    b.add_argument("--hd", action="store_true", help="1080x1920")
    b.add_argument("--crf", type=int, default=None)
    b.add_argument("--preset", default=None)
    b.add_argument("--engine", choices=["flow", "api"], default="flow")
    b.set_defaults(func=build)

    d = sub.add_parser("demo", help="فيديو تجربة من غير أي ملفات")
    d.add_argument("--out", default=None)
    d.add_argument("--fast", action="store_true")
    d.add_argument("--hd", action="store_true")
    d.add_argument("--crf", type=int, default=None)
    d.add_argument("--preset", default=None)
    d.add_argument("--engine", choices=["flow", "api"], default="flow")
    d.set_defaults(func=demo)

    pl = sub.add_parser("plan", help="حدّث برومبتات Flow بعد ما تعدّل المشروع")
    pl.add_argument("project")
    pl.set_defaults(func=plan)

    c = sub.add_parser("check", help="اتأكد إن كل حاجة متسطّبة")
    c.set_defaults(func=check)

    args = ap.parse_args(argv)
    return args.func(args)
