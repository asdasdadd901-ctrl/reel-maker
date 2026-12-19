"""Pluggable motion engines.

Two modes behind one command:

  flow  (default, free)  — the tool never calls a model. It animates the photo
                           itself (camera moves, punch-ins) and, when you have
                           real motion clips in clips/, it drops them in.

  api   (paid, optional) — a hook for a paid video model (Veo / Kling /
                           Runway). Nothing is bought or signed up here; you
                           supply the key and the small adapter yourself.
"""

from __future__ import annotations

import os

from .render import BuildError


class NotConfigured(BuildError):
    pass


def generate_motion(scene: dict, photo: str, out_path: str, cfg: dict) -> str:
    """Adapter point for a paid video model.

    To wire one up: read the key from an env var, call the provider with the
    photo and the scene's prompt, save the clip to out_path and return it.
    Keep it under ~10 seconds of video and 9:16, that is all the timeline wants.
    """
    key_env = os.environ.get("REEL_API_KEY")
    if not key_env:
        raise NotConfigured(
            "وضع الـ API مش متظبط: مفيش مفتاح.\n"
            "حط مفتاحك في متغير بيئة اسمه REEL_API_KEY، وبعدين اكتب المحوّل "
            "بتاع المزوّد في reelkit/engines.py (الدالة generate_motion).\n"
            "أو استخدم الوضع المجاني: --engine flow"
        )
    raise NotConfigured(
        "المفتاح موجود، بس محوّل المزوّد لسه فاضي في reelkit/engines.py. "
        "افتح الملف وكمّل الدالة، أو استخدم --engine flow."
    )
