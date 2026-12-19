"""ffmpeg orchestration: stills and clips -> one vertical video."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys

from . import text as T
from . import sfx as S

MOVES = ("zoom_in", "zoom_out", "pan_left", "pan_right", "pan_up",
         "pan_down", "punch_in", "punch_out", "shake", "static")


class BuildError(RuntimeError):
    pass


def need_ffmpeg() -> None:
    if shutil.which("ffmpeg") is None:
        raise BuildError(
            "مش لاقي ffmpeg. نزّله وحطه في الـ PATH الأول (شوف README، قسم التنصيب)."
        )


def run(cmd: list) -> None:
    p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if p.returncode != 0:
        tail = p.stderr.decode("utf-8", "ignore").strip().splitlines()[-12:]
        raise BuildError("ffmpeg فشل:\n" + "\n".join(tail))


def duration_of(path: str) -> float:
    p = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=nw=1:nk=1", path],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    )
    try:
        return float(p.stdout.decode().strip())
    except ValueError:
        raise BuildError(f"مش قادر أقرأ طول الملف: {path}")


def _zoom_expr(move: str, frames: int) -> tuple:
    """Return (z, x, y) expressions for zoompan; p = progress 0..1."""
    f = max(2, frames - 1)
    p = f"(on/{f})"
    cx, cy = "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"
    if move == "zoom_in":
        return f"1+0.13*{p}", cx, cy
    if move == "zoom_out":
        return f"1.13-0.13*{p}", cx, cy
    if move == "pan_left":
        return "1.16", f"(iw-iw/zoom)*(1-{p})", cy
    if move == "pan_right":
        return "1.16", f"(iw-iw/zoom)*{p}", cy
    if move == "pan_up":
        return "1.16", cx, f"(ih-ih/zoom)*(1-{p})"
    if move == "pan_down":
        return "1.16", cx, f"(ih-ih/zoom)*{p}"
    if move == "punch_in":
        return f"1+0.30*min({p}/0.16,1)", cx, cy
    if move == "punch_out":
        return f"1.30-0.30*min({p}/0.16,1)", cx, cy
    if move == "shake":
        return "1.10", f"{cx}+10*sin(on*2.1)", f"{cy}+10*cos(on*2.7)"
    return "1", cx, cy


def _caption_filters(caps: list, start_index: int, cfg) -> tuple:
    """Build per-caption prep chains and overlay chains."""
    pre, overlays = [], []
    for i, c in enumerate(caps):
        idx = start_index + i
        pre.append(
            f"[{idx}:v]format=rgba,"
            f"fade=t=in:st={c['start']:.3f}:d=0.07:alpha=1[c{i}]"
        )
        y0 = f"{float(c.get('y', 0.42)):.4f}*H-h/2"
        x_expr = "(W-w)/2"
        if c.get("shake"):
            x_expr = "(W-w)/2+5*sin(t*47)"
        y_expr = f"{y0}+46*max(0,1-(t-{c['start']:.3f})/0.13)"
        overlays.append(
            f"[v{i}][c{i}]overlay=x='{x_expr}':y='{y_expr}':"
            f"enable='between(t,{c['start']:.3f},{c['end']:.3f})'[v{i+1}]"
        )
    return pre, overlays


def render_scene(scene: dict, index: int, work: str, cfg: dict) -> str:
    W, H, FPS = cfg["w"], cfg["h"], cfg["fps"]
    dur = float(scene["duration"])
    frames = max(2, int(round(dur * FPS)))
    src = scene["source"]
    is_video = scene.get("kind") == "clip"
    SW, SH = int(W * 1.25), int(H * 1.25)
    z, x, y = _zoom_expr(scene.get("move", "zoom_in"), frames)

    speed = float(scene.get("speed", 1.0))
    cmd = ["ffmpeg", "-y", "-loglevel", "error"]
    if is_video:
        need = dur * speed if speed != 1.0 else dur
        cmd += ["-t", f"{need:.3f}", "-i", src]
    else:
        cmd += ["-loop", "1", "-framerate", str(FPS), "-t", f"{dur:.3f}", "-i", src]

    caps = scene.get("captions") or []
    for c in caps:
        cmd += ["-loop", "1", "-framerate", str(FPS), "-i", c["_png"]]

    chain = [
        f"[0:v]scale={SW}:{SH}:force_original_aspect_ratio=increase,"
        f"crop={SW}:{SH},setsar=1",
    ]
    if is_video and float(scene.get("speed", 1.0)) != 1.0:
        chain.append(f"setpts=PTS/{float(scene['speed']):.4f}")
    chain.append(f"fps={FPS}")
    chain.append(
        f"zoompan=z='{z}':x='{x}':y='{y}':d=1:s={W}x{H}:fps={FPS}"
    )
    chain.append("format=yuv420p")
    if scene.get("flash"):
        chain.append("fade=t=in:st=0:d=0.08:color=white")
    graph = ",".join(chain) + "[v0]"

    pre, overlays = _caption_filters(caps, 1, cfg)
    parts = [graph] + pre + overlays
    last = f"v{len(caps)}"
    out = os.path.join(work, f"scene_{index:03d}.mp4")
    cmd += ["-filter_complex", ";".join(parts), "-map", f"[{last}]",
            "-r", str(FPS), "-c:v", "libx264", "-preset", cfg["preset"],
            "-crf", str(cfg["crf"]), "-pix_fmt", "yuv420p",
            "-t", f"{dur:.3f}", out]
    run(cmd)
    return out


def concat(parts: list, out_path: str, work: str) -> None:
    lst = os.path.join(work, "concat.txt")
    with open(lst, "w", encoding="utf-8") as f:
        for p in parts:
            f.write(f"file '{os.path.abspath(p)}'\n")
    run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0",
         "-i", lst, "-c", "copy", out_path])


def add_audio(video: str, project: dict, out_path: str, work: str) -> None:
    dur = duration_of(video)
    music = project.get("music") or {}
    sfx_events = project.get("_sfx_events") or []
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-i", video]
    filters, labels = [], []
    n = 1

    if music.get("file"):
        cmd += ["-stream_loop", "-1", "-i", music["file"]]
        filters.append(f"[{n}:a]volume={float(music.get('volume', 0.35)):.2f},"
                       f"afade=t=in:st=0:d=0.3,"
                       f"afade=t=out:st={max(0.0, dur-0.7):.2f}:d=0.7[mus]")
        labels.append("[mus]")
        n += 1
    elif music.get("auto"):
        bed = S.make_bed(os.path.join(work, "bed.wav"), dur + 0.2,
                         bpm=int(music.get("bpm", 118)))
        cmd += ["-i", bed]
        filters.append(f"[{n}:a]volume={float(music.get('volume', 0.30)):.2f},"
                       f"afade=t=out:st={max(0.0, dur-0.7):.2f}:d=0.7[mus]")
        labels.append("[mus]")
        n += 1

    for i, ev in enumerate(sfx_events):
        kind = ev["kind"]
        wav = os.path.join(work, f"sfx_{i}_{kind}.wav")
        if not os.path.exists(wav):
            S.make_sfx(kind, wav)
        cmd += ["-i", wav]
        ms = int(max(0.0, ev["at"]) * 1000)
        filters.append(f"[{n}:a]volume={float(ev.get('volume', 0.9)):.2f},"
                       f"adelay={ms}:all=1[s{i}]")
        labels.append(f"[s{i}]")
        n += 1

    if not labels:
        run(["ffmpeg", "-y", "-loglevel", "error", "-i", video,
             "-c", "copy", "-movflags", "+faststart", out_path])
        return

    filters.append("".join(labels) +
                   f"amix=inputs={len(labels)}:normalize=0:dropout_transition=0[aout]")
    full = cmd + ["-filter_complex", ";".join(filters), "-map", "0:v",
                  "-map", "[aout]", "-c:v", "copy", "-c:a", "aac",
                  "-b:a", "160k", "-movflags", "+faststart", "-shortest", out_path]
    try:
        run(full)
    except BuildError:
        filters[-1] = filters[-1].replace(":normalize=0", "")
        full[full.index("-filter_complex") + 1] = ";".join(filters)
        run(full)
