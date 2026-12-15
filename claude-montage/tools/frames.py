#!/usr/bin/env python3
"""frames.py — разбор эталона и проверка рендера по кадрам (без ffmpeg, через PyAV).

  python3 frames.py info  ролик.mp4                      длительность, fps, размер, звук
  python3 frames.py cuts  ролик.mp4 [--thr 28]           склейки (смена кадра) с таймкодами
  python3 frames.py sheet ролик.mp4 out.jpg [--every 1]  контакт-лист: кадр каждые N секунд с таймкодом
  python3 frames.py grab  ролик.mp4 out_dir 1.2 3.4 …    отдельные кадры по секундам
  python3 frames.py compare эталон.mp4 наш.mp4 out.jpg [--every 2]   пары кадров рядом: эталон | наш

Claude смотрит sheet/compare глазами и сверяет: ничего не обрезано, субтитры видны и по центру,
нет повторов, темп совпадает с эталоном.
"""
import os, sys
import av
from PIL import Image, ImageDraw, ImageFont


def info(path):
    c = av.open(path)
    v = c.streams.video[0] if c.streams.video else None
    a = c.streams.audio[0] if c.streams.audio else None
    d = dict(file=os.path.basename(path), dur=round(float(c.duration) / 1e6, 3) if c.duration else None)
    if v:
        d.update(w=v.codec_context.width, h=v.codec_context.height, fps=round(float(v.average_rate or v.guessed_rate), 3),
                 frames=v.frames)
    if a:
        d.update(audio="%d Hz, %d ch" % (a.rate, a.channels))
    return d


def iter_frames(path, step=None, times=None, small=None):
    """Отдаёт (t, PIL.Image). step — шаг в секундах; times — список секунд."""
    c = av.open(path)
    v = c.streams.video[0]
    v.thread_type = "AUTO"
    want = sorted(times) if times else None
    nxt = 0.0
    wi = 0
    for fr in c.decode(v):
        t = float(fr.pts * v.time_base) if fr.pts is not None else 0
        if want is not None:
            if wi >= len(want):
                break
            if t + 1e-3 < want[wi]:
                continue
            while wi < len(want) and t + 1e-3 >= want[wi]:
                wi += 1
        elif step is not None:
            if t + 1e-3 < nxt:
                continue
            nxt += step
        img = fr.to_image()
        if small:
            img.thumbnail((small, small))
        yield t, img


def font(sz):
    for p in ("/System/Library/Fonts/Supplemental/Arial Bold.ttf", "/System/Library/Fonts/Helvetica.ttc"):
        if os.path.exists(p):
            return ImageFont.truetype(p, sz)
    return ImageFont.load_default()


def stamp(img, text):
    d = ImageDraw.Draw(img)
    f = font(max(14, img.width // 14))
    d.rectangle([0, 0, img.width, f.size + 10], fill=(0, 0, 0))
    d.text((6, 4), text, fill=(255, 255, 0), font=f)
    return img


def sheet(path, out, every=1.0, cols=8, cell=260):
    imgs = [stamp(im, "%.2f" % t) for t, im in iter_frames(path, step=every, small=cell)]
    if not imgs:
        sys.exit("нет кадров")
    w, h = imgs[0].size
    rows = (len(imgs) + cols - 1) // cols
    S = Image.new("RGB", (cols * w, rows * h), (30, 30, 30))
    for i, im in enumerate(imgs):
        S.paste(im, ((i % cols) * w, (i // cols) * h))
    S.save(out, quality=85)
    return out, len(imgs)


def cuts(path, thr=28.0):
    import numpy as np
    prev = None; res = []
    for t, im in iter_frames(path, step=0, small=96):
        a = np.asarray(im.convert("L"), dtype=np.float32)
        if prev is not None and a.shape == prev.shape:
            diff = float(np.abs(a - prev).mean())
            if diff > thr:
                res.append((round(t, 3), round(diff, 1)))
        prev = a
    return res


def compare(ref, ours, out, every=2.0, cell=360):
    di = info(ref)["dur"] or 0
    do = info(ours)["dur"] or 0
    times = [round(i * every, 3) for i in range(int(min(di, do) / every) + 1)]
    A = dict((round(t / every) * every, im) for t, im in iter_frames(ref, times=times, small=cell))
    B = dict((round(t / every) * every, im) for t, im in iter_frames(ours, times=times, small=cell))
    keys = [k for k in sorted(A) if k in B]
    w, h = A[keys[0]].size
    pairs_per_row = 3
    rows = (len(keys) + pairs_per_row - 1) // pairs_per_row
    S = Image.new("RGB", (pairs_per_row * (2 * w + 12), rows * h), (40, 40, 40))
    for i, k in enumerate(keys):
        x = (i % pairs_per_row) * (2 * w + 12); y = (i // pairs_per_row) * h
        S.paste(stamp(A[k].copy(), "эталон %.1f" % k), (x, y))
        S.paste(stamp(B[k].resize((w, h)).copy(), "наш %.1f" % k), (x + w, y))
    S.save(out, quality=85)
    return out, len(keys)


def main(a):
    if not a or a[0] in ("-h", "--help"):
        print(__doc__); return
    cmd = a[0]
    opt = lambda k, d=None: a[a.index(k) + 1] if k in a else d
    if cmd == "info":
        print(info(a[1]))
    elif cmd == "cuts":
        c = cuts(a[1], float(opt("--thr", 28)))
        d = info(a[1])["dur"] or 0
        print("склеек: %d на %.1f с → в среднем кадр %.2f с" % (len(c), d, d / max(1, len(c) + 1)))
        for t, df in c:
            print("%7.2f  (разница %.0f)" % (t, df))
    elif cmd == "sheet":
        print(sheet(a[1], a[2], float(opt("--every", 1))))
    elif cmd == "grab":
        os.makedirs(a[2], exist_ok=True)
        for t, im in iter_frames(a[1], times=[float(x) for x in a[3:]]):
            p = os.path.join(a[2], "f_%07.2f.jpg" % t); im.save(p, quality=90); print(p)
    elif cmd == "compare":
        print(compare(a[1], a[2], a[3], float(opt("--every", 2))))
    else:
        print(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
