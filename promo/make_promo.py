"""Собирает проморолик 720×1280 из снимков экрана игры: заставка, сцены с подписями, финальная карточка и музыка.

Run:  C:\\TST\\python.exe make_promo.py promo.json

promo.json:
  {"title": "...", "subtitle": "...", "url": "...", "poster": "poster.jpg",
   "out": "out/Name_promo_720p.mp4",
   "scenes": [{"img": "shots/01.jpg", "caption": "..."}]}
"""
import json
import os
import sys
from fractions import Fraction

import av
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from music import RATE, music

HERE = os.path.dirname(os.path.abspath(__file__))
W, H, FPS = 720, 1280, 30
INTRO, SCENE, OUTRO, FADE = 3.0, 4.2, 3.8, 0.35
FONT_B = r"C:\Windows\Fonts\segoeuib.ttf"
FONT_S = r"C:\Windows\Fonts\seguisb.ttf"
INK, ACCENT = (255, 255, 255), (255, 214, 102)


def font(path, size):
    return ImageFont.truetype(path, size)


def cover(im, zoom=1.0):
    s = max(W / im.width, H / im.height) * zoom
    big = im.resize((round(im.width * s), round(im.height * s)), Image.LANCZOS)
    x, y = (big.width - W) // 2, (big.height - H) // 2
    return big.crop((x, y, x + W, y + H))


def wrap(draw, text, fnt, maxw):
    lines, cur = [], ""
    for word in text.split():
        trial = (cur + " " + word).strip()
        if draw.textlength(trial, font=fnt) <= maxw:
            cur = trial
        else:
            lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    return lines


def centered(draw, lines, fnt, y, fill, gap):
    for i, line in enumerate(lines):
        tw = draw.textlength(line, font=fnt)
        draw.text(((W - tw) / 2, y + i * gap), line, font=fnt, fill=fill)
    return y + len(lines) * gap


def intro_frame(poster, cfg, t):
    base = cover(poster, 1.0 + 0.05 * t / INTRO).convert("RGBA")
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    for y in range(H - 460, H):
        d.line([(0, y), (W, y)], fill=(8, 10, 28, int(235 * (y - (H - 460)) / 460)))
    y = centered(d, wrap(d, cfg["title"], font(FONT_B, 62), W - 100), font(FONT_B, 62), H - 330, INK, 74)
    centered(d, [cfg["subtitle"]], font(FONT_S, 34), y + 14, ACCENT, 44)
    return Image.alpha_composite(base, ov).convert("RGB")


def outro_frame(backdrop, cfg, t):
    base = cover(backdrop, 1.05).filter(ImageFilter.GaussianBlur(18)).convert("RGBA")
    ov = Image.new("RGBA", (W, H), (8, 10, 28, 185))
    d = ImageDraw.Draw(ov)
    y = centered(d, wrap(d, cfg["title"], font(FONT_B, 58), W - 100), font(FONT_B, 58), 430, INK, 70)
    centered(d, [cfg["subtitle"]], font(FONT_S, 32), y + 10, ACCENT, 42)
    centered(d, ["Играть:"], font(FONT_S, 32), y + 110, INK, 42)
    centered(d, [cfg["url"]], font(FONT_B, 30), y + 160, ACCENT, 40)
    centered(d, ["Бесплатно · в браузере · без установки"], font(FONT_S, 26), y + 230, (220, 224, 245), 34)
    return Image.alpha_composite(base, ov).convert("RGB")


def scene_frame(im, caption, t):
    base = cover(im, 1.0 + 0.06 * t / SCENE).convert("RGBA")
    alpha = min(1.0, max(0.0, (t - 0.25) / 0.35))
    if alpha <= 0:
        return base.convert("RGB")
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    f = font(FONT_B, 34)
    lines = wrap(d, caption, f, W - 130)
    box_h = 44 * len(lines) + 36
    top = H - 96 - box_h
    d.rounded_rectangle((40, top, W - 40, top + box_h), radius=26, fill=(12, 16, 40, int(215 * alpha)))
    centered(d, lines, f, top + 18, INK + (int(255 * alpha),), 44)
    return Image.alpha_composite(base, ov).convert("RGB")


def main():
    with open(sys.argv[1], encoding="utf-8") as f:
        cfg = json.load(f)
    poster = Image.open(os.path.join(HERE, cfg["poster"])).convert("RGB")
    scenes = [(Image.open(os.path.join(HERE, s["img"])).convert("RGB"), s["caption"]) for s in cfg["scenes"]]
    total = INTRO + SCENE * len(scenes) + OUTRO
    out = os.path.join(HERE, cfg["out"])
    os.makedirs(os.path.dirname(out), exist_ok=True)

    sound = music(total + 4.0)[:, 4 * RATE:]              # без вступления с часами
    tail = int(1.2 * RATE)
    sound[:, -tail:] *= np.linspace(1, 0, tail, dtype=np.float32)

    def frame_at(index, t):
        if index == 0:
            return intro_frame(poster, cfg, t)
        if index == len(scenes) + 1:
            return outro_frame(scenes[0][0], cfg, t)
        return scene_frame(scenes[index - 1][0], scenes[index - 1][1], t)

    def locate(t):
        if t < INTRO:
            return 0, t, INTRO
        t -= INTRO
        if t < SCENE * len(scenes):
            i = int(t // SCENE)
            return i + 1, t - i * SCENE, SCENE
        return len(scenes) + 1, t - SCENE * len(scenes), OUTRO

    n = int(total * FPS)
    with av.open(out, "w", options={"movflags": "faststart"}) as box:
        v = box.add_stream("libx264", rate=FPS)
        v.width, v.height, v.pix_fmt = W, H, "yuv420p"
        v.options = {"crf": "23", "preset": "medium", "profile": "high", "level": "3.1"}
        a = box.add_stream("aac", rate=RATE)
        a.layout = "stereo"
        a.bit_rate = 160_000
        pos, chunk = 0, 1024
        for i in range(n):
            index, local, dur = locate(i / FPS)
            frame = frame_at(index, local)
            if index > 0 and local < FADE:
                frame = Image.blend(frame_at(index - 1, locate(i / FPS - local)[2]), frame, local / FADE)
            for p in v.encode(av.VideoFrame.from_image(frame)):
                box.mux(p)
            while pos < (i + 1) / FPS * RATE and pos < sound.shape[1]:
                part = sound[:, pos:pos + chunk]
                if part.shape[1] < chunk:
                    part = np.pad(part, ((0, 0), (0, chunk - part.shape[1])))
                fr = av.AudioFrame.from_ndarray(np.ascontiguousarray(part), format="fltp", layout="stereo")
                fr.sample_rate, fr.pts, fr.time_base = RATE, pos, Fraction(1, RATE)
                for p in a.encode(fr):
                    box.mux(p)
                pos += chunk
        for p in v.encode():
            box.mux(p)
        while pos < sound.shape[1]:
            part = sound[:, pos:pos + chunk]
            if part.shape[1] < chunk:
                part = np.pad(part, ((0, 0), (0, chunk - part.shape[1])))
            fr = av.AudioFrame.from_ndarray(np.ascontiguousarray(part), format="fltp", layout="stereo")
            fr.sample_rate, fr.pts, fr.time_base = RATE, pos, Fraction(1, RATE)
            for p in a.encode(fr):
                box.mux(p)
            pos += chunk
        for p in a.encode():
            box.mux(p)

    with av.open(out) as box:
        s = box.streams.video[0]
        print(f"{s.width}x{s.height}, {float(box.duration) / 1e6:.1f} s, {os.path.getsize(out) / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
