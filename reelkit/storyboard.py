"""Turn one photo + an idea into an editable storyboard (a project.json).

The planner is rule based on purpose: no model calls, no keys, runs offline.
It gives a comic 5-beat shape (open / build / hit / reaction / twist) that you
then edit by hand, which is what makes the output yours instead of generic.
"""

from __future__ import annotations

import json
import os
import re

STAMPS = ["بوووم", "يا نهار", "إيه ده!", "مش معقول", "هووووب", "لأ لأ لأ",
          "استنى استنى", "خدعة", "يا سلااام"]

BEATS = [
    {"name": "open", "move": "zoom_in", "sfx": "whoosh", "style": "outline",
     "color": "#FFFFFF", "bg": "#111111", "dur": 2.6, "y": 0.30},
    {"name": "build", "move": "pan_right", "sfx": "whoosh", "style": "banner",
     "color": "#FFFFFF", "bg": "#111111", "dur": 2.6, "y": 0.28},
    {"name": "hit", "move": "punch_in", "sfx": "boom", "style": "burst",
     "color": "#FFD400", "bg": "#E11D48", "dur": 1.5, "y": 0.38, "flash": True},
    {"name": "react", "move": "shake", "sfx": "thud", "style": "burst",
     "color": "#FFFFFF", "bg": "#1D4ED8", "dur": 2.6, "y": 0.44},
    {"name": "twist", "move": "punch_out", "sfx": "cluck", "style": "banner",
     "color": "#FFD400", "bg": "#111111", "dur": 2.2, "y": 0.34},
]

SPLIT = re.compile(r"[،,\.\!\?؟\n:؛;]+")


def phrases(idea: str) -> list:
    out = [p.strip() for p in SPLIT.split(idea or "") if p.strip()]
    return out


def plan(photo: str, idea: str, scenes: int = 5, total_seconds: float = None) -> dict:
    ps = phrases(idea)
    n = scenes
    if len(ps) > n:
        n = min(len(ps), 8)
    project = {
        "title": (ps[0] if ps else "فيديو"),
        "size": [1080, 1920],
        "fps": 30,
        "photo": os.path.basename(photo),
        "idea": idea,
        "music": {"auto": True, "bpm": 118, "volume": 0.30},
        "scenes": [],
    }
    scale = 1.0
    if total_seconds:
        base = sum(BEATS[i % len(BEATS)]["dur"] for i in range(n))
        scale = max(0.5, min(2.0, float(total_seconds) / base))

    for i in range(n):
        beat = BEATS[i % len(BEATS)]
        text = ps[i] if i < len(ps) else STAMPS[i % len(STAMPS)]
        words = text.split()
        if len(words) > 5:                      # stamps stay short and punchy
            text = " ".join(words[:5])
        dur = round(beat["dur"] * scale, 2)
        scene = {
            "name": beat["name"],
            "source": "images/" + os.path.basename(photo),
            "clip": f"clips/{i + 1:02d}.mp4",
            "duration": dur,
            "move": beat["move"],
            "flash": beat.get("flash", False),
            "captions": [{
                "text": text,
                "start": 0.15,
                "end": round(max(0.6, dur - 0.15), 2),
                "style": beat["style"],
                "color": beat["color"],
                "bg": beat["bg"],
                "size": 118 if beat["style"] == "burst" else 92,
                "y": beat["y"],
                "rotate": -6 if i % 2 == 0 else 5,
            }],
        }
        project["scenes"].append(scene)
    project["music"]["auto"] = True
    return project


def flow_prompts(project: dict) -> str:
    """Markdown he can follow while generating motion clips in Flow."""
    lines = ["# برومبتات Flow — حركة حقيقية لكل مشهد", "",
             "الصق وصف المشهد في Flow مع الصورة نفسها، واختار مقطع ٤ ثواني رأسية.",
             "بعد ما تنزّل المقاطع، سمّيهم 01.mp4 و 02.mp4 … وحطهم في فولدر clips.",
             "البرنامج هيستبدل الصور بالمقاطع لوحده في المرة الجاية.", ""]
    t = 0.0
    for i, s in enumerate(project["scenes"], 1):
        dur = float(s["duration"])
        cap = (s.get("captions") or [{}])[0].get("text", "")
        lines += [
            f"## مشهد {i} — من {t:.1f} لـ {t + dur:.1f} ثانية",
            f"- الصورة: `{s['source']}`",
            f"- الحركة: `{s.get('move', 'zoom_in')}`",
            "- الوصف للصق في Flow:",
            "",
            f"> {cap} — لقطة رأسية ٩:١٦، واقعية، حركة كاميرا واحدة واضحة، "
            f"إضاءة طبيعية، من غير أي كتابة على الشاشة، ٤ ثواني.",
            "",
        ]
        t += dur
    return "\n".join(lines)


def save(project: dict, folder: str, photo_path: str) -> str:
    os.makedirs(os.path.join(folder, "images"), exist_ok=True)
    os.makedirs(os.path.join(folder, "clips"), exist_ok=True)
    os.makedirs(os.path.join(folder, "out"), exist_ok=True)
    dst = os.path.join(folder, "images", os.path.basename(photo_path))
    if os.path.abspath(photo_path) != os.path.abspath(dst):
        with open(photo_path, "rb") as f, open(dst, "wb") as g:
            g.write(f.read())
    path = os.path.join(folder, "project.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(project, f, ensure_ascii=False, indent=2)
    with open(os.path.join(folder, "flow_prompts.md"), "w", encoding="utf-8") as f:
        f.write(flow_prompts(project))
    return path
