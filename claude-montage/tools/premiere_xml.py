#!/usr/bin/env python3
"""premiere_xml.py — Premiere ⇄ Claude через Final Cut Pro XML (xmeml).

ЧТЕНИЕ (шаг 3 гайда: File > Export > Final Cut Pro XML):
  python3 premiere_xml.py read монтаж.xml [--json out.json]
    → fps, длительность, клипы по дорожкам (вход/выход, файл, скорость), уровни звука в dB,
      таблица звуков (что, когда, насколько тише голоса).

ЗАПИСЬ (шаг 6: звук в Premiere):
  python3 premiere_xml.py write plan.json out.xml
    plan.json = {"name": "рилс", "fps": 25, "w": 1080, "h": 1920,
                 "video": "/путь/рендер.mp4",
                 "voice": {"file": "/путь/голос.wav", "db": 0},
                 "music": {"file": "/путь/бит.mp3", "db": -22},           (необязательно)
                 "sfx": [{"t": 1.20, "file": "/путь/click.wav", "db": -6, "name": "Button Click"}, ...]}
    → File > Import в Premiere: секвенция с видео на V1, голосом на A1, музыкой на A2, звуками на A3+.
"""
import json, os, sys, math
import xml.etree.ElementTree as ET
from urllib.parse import quote, unquote, urlparse


# ---------------- чтение ----------------
def _rate(el):
    r = el.find("rate") if el is not None else None
    if r is None:
        return None, False
    tb = float(r.findtext("timebase", "25"))
    ntsc = (r.findtext("ntsc", "FALSE").upper() == "TRUE")
    return (tb * 1000 / 1001 if ntsc else tb), ntsc


def _path(url):
    if not url:
        return None
    u = urlparse(url)
    p = unquote(u.path if u.scheme else url)
    if p.startswith("/localhost/"):
        p = p[len("/localhost"):]
    return p


def gain_db(clip):
    """Уровень клипа в dB из фильтра Audio Levels (в xmeml хранится линейный множитель)."""
    for f in clip.iter("filter"):
        eff = f.find("effect")
        if eff is None:
            continue
        if eff.findtext("effectid") in ("audiolevels",) or eff.findtext("name") in ("Audio Levels",):
            for p in eff.iter("parameter"):
                if p.findtext("parameterid") == "level" or p.findtext("name") == "Level":
                    kf = p.findall("keyframe")
                    v = p.findtext("value")
                    if v is None and kf:
                        v = kf[0].findtext("value")
                    try:
                        lin = float(v)
                        return round(20 * math.log10(lin), 1) if lin > 0 else -99.0, bool(kf)
                    except (TypeError, ValueError):
                        return None, bool(kf)
    return 0.0, False


def read(path):
    root = ET.parse(path).getroot()
    seq = root.find(".//sequence")
    if seq is None:
        sys.exit("в XML нет sequence")
    fps, _ = _rate(seq)
    files = {}
    for f in root.iter("file"):
        if f.get("id") and f.find("pathurl") is not None:
            files[f.get("id")] = dict(name=f.findtext("name"), path=_path(f.findtext("pathurl")))
    fmt = seq.find("media/video/format/samplecharacteristics")
    out = dict(name=seq.findtext("name"), fps=round(fps, 3), dur=round(int(seq.findtext("duration", "0")) / fps, 3),
               w=int(fmt.findtext("width", "0")) if fmt is not None else None,
               h=int(fmt.findtext("height", "0")) if fmt is not None else None, video=[], audio=[])
    for kind in ("video", "audio"):
        for ti, tr in enumerate(seq.findall("media/%s/track" % kind), 1):
            for c in tr.findall("clipitem"):
                st, en = int(c.findtext("start", "-1")), int(c.findtext("end", "-1"))
                ci, co = int(c.findtext("in", "0")), int(c.findtext("out", "0"))
                fe = c.find("file")
                fid = fe.get("id") if fe is not None else None
                info = files.get(fid, {})
                if fe is not None and fe.find("pathurl") is not None:
                    info = dict(name=fe.findtext("name"), path=_path(fe.findtext("pathurl")))
                sp = None
                for f in c.iter("effect"):
                    if f.findtext("effectid") == "timeremap":
                        for p in f.iter("parameter"):
                            if p.findtext("parameterid") == "speed":
                                sp = float(p.findtext("value", "100"))
                item = dict(track=ti, name=c.findtext("name"), file=info.get("path"),
                            start=round(st / fps, 3) if st >= 0 else None, end=round(en / fps, 3) if en >= 0 else None,
                            src_in=round(ci / fps, 3), src_out=round(co / fps, 3),
                            enabled=c.findtext("enabled", "TRUE").upper() == "TRUE")
                if sp and abs(sp - 100) > 0.01:
                    item["speed"] = sp
                if kind == "audio":
                    db, anim = gain_db(c)
                    item["db"] = db
                    if anim:
                        item["db_keyframes"] = True
                out[kind].append(item)
    return out


def summary(d):
    L = ["Секвенция «%s»: %.2f с, %s fps, %sx%s" % (d["name"], d["dur"], d["fps"], d["w"], d["h"])]
    vt = sorted(set(c["track"] for c in d["video"]))
    L.append("Видео: %d клипов на %d дорожках" % (len(d["video"]), len(vt)))
    v1 = sorted([c for c in d["video"] if c["start"] is not None], key=lambda c: c["start"])
    if v1:
        lens = sorted(c["end"] - c["start"] for c in v1)
        L.append("  средний клип %.2f с, медиана %.2f с" % (sum(lens) / len(lens), lens[len(lens) // 2]))
    # голос = самый длинный звуковой клип/дорожка с наибольшей суммарной длиной
    by_track = {}
    for c in d["audio"]:
        if c["start"] is None:
            continue
        by_track.setdefault(c["track"], []).append(c)
    if by_track:
        voice_tr = max(by_track, key=lambda t: sum(c["end"] - c["start"] for c in by_track[t]))
        vdb = [c["db"] for c in by_track[voice_tr] if c.get("db") is not None]
        vref = max(vdb) if vdb else 0
        L.append("Голос: дорожка A%d, уровень %s dB" % (voice_tr, vref))
        L.append("Звуки (время | файл | dB | относительно голоса):")
        for t in sorted(by_track):
            if t == voice_tr:
                continue
            for c in sorted(by_track[t], key=lambda c: c["start"]):
                rel = (c["db"] - vref) if c.get("db") is not None else None
                L.append("  %6.2f  A%d  %-34s %6s dB  %s" % (c["start"], t, (c["name"] or "")[:34], c.get("db"),
                                                         "(%+.1f)" % rel if rel is not None else ""))
    return "\n".join(L)


# ---------------- запись ----------------
def real(path):
    """macOS хранит имена в NFD («й», «ё» = две буквы) — находим файл, как бы ни было набрано имя (по каждой папке пути)."""
    import unicodedata
    if os.path.exists(path):
        return path
    N = lambda x: " ".join(unicodedata.normalize("NFC", x).replace("\u00a0", " ").split())
    cur = "/"
    for part in [x for x in os.path.abspath(path).split("/") if x]:
        nxt = os.path.join(cur, part)
        if not os.path.exists(nxt):
            try:
                hit = [f for f in os.listdir(cur) if N(f) == N(part)]
            except OSError:
                hit = []
            if not hit:
                sys.exit("нет файла: " + path)
            nxt = os.path.join(cur, hit[0])
        cur = nxt
    return cur


def probe(path):
    import av
    path = real(path)
    c = av.open(path)
    dur = float(c.duration) / 1e6 if c.duration else 0
    a = c.streams.audio[0] if c.streams.audio else None
    v = c.streams.video[0] if c.streams.video else None
    return dict(dur=dur, rate=a.rate if a else 48000, ch=a.channels if a else 2,
                w=v.codec_context.width if v else None, h=v.codec_context.height if v else None)


def sub(parent, tag, text=None, **attr):
    e = ET.SubElement(parent, tag, attr)
    if text is not None:
        e.text = str(text)
    return e


def rate_el(parent, fps):
    r = sub(parent, "rate")
    ntsc = abs(fps - round(fps)) > 0.01
    sub(r, "timebase", int(round(fps)))
    sub(r, "ntsc", "TRUE" if ntsc else "FALSE")
    return r


def file_el(parent, fid, path, fps, meta, with_video):
    f = sub(parent, "file", id=fid)
    sub(f, "name", os.path.basename(path))
    sub(f, "pathurl", "file://localhost" + quote(os.path.abspath(path)))
    rate_el(f, fps)
    sub(f, "duration", int(round(meta["dur"] * fps)))
    m = sub(f, "media")
    if with_video and meta.get("w"):
        sc = sub(sub(m, "video"), "samplecharacteristics")
        sub(sc, "width", meta["w"]); sub(sc, "height", meta["h"])
    a = sub(m, "audio")
    sc = sub(a, "samplecharacteristics")
    sub(sc, "depth", 16); sub(sc, "samplerate", meta["rate"])
    sub(a, "channelcount", meta["ch"])
    return f


def level_filter(parent, db):
    f = sub(parent, "filter")
    e = sub(f, "effect")
    sub(e, "name", "Audio Levels"); sub(e, "effectid", "audiolevels")
    sub(e, "effectcategory", "audiolevels"); sub(e, "effecttype", "audiolevels"); sub(e, "mediatype", "audio")
    p = sub(e, "parameter", authoringApp="PremierePro")
    sub(p, "parameterid", "level"); sub(p, "name", "Level")
    sub(p, "valuemin", 0); sub(p, "valuemax", 3.98109)
    sub(p, "value", round(10 ** (db / 20.0), 6))


def write(plan, out):
    fps = float(plan.get("fps", 25))
    W, H = plan.get("w", 1080), plan.get("h", 1920)
    root = ET.Element("xmeml", version="4")
    seq = sub(root, "sequence", id="sequence-1")
    sub(seq, "name", plan.get("name", "Claude звук"))
    rate_el(seq, fps)
    media = sub(seq, "media")
    vid = sub(media, "video")
    fmt = sub(sub(vid, "format"), "samplecharacteristics")
    rate_el(fmt, fps); sub(fmt, "width", W); sub(fmt, "height", H)
    sub(fmt, "pixelaspectratio", "square")
    aud = sub(media, "audio")
    files_done = {}
    n = [0]
    total = [0]

    def clip(track, path, start, db=None, name=None, kind="audio", length=None, link_video=False):
        path = real(path)
        meta = probe(path)
        n[0] += 1
        ln = length if length is not None else meta["dur"]
        st = int(round(start * fps)); en = st + max(1, int(round(ln * fps)))
        total[0] = max(total[0], en)
        c = sub(track, "clipitem", id="clipitem-%d" % n[0])
        sub(c, "name", name or os.path.basename(path))
        sub(c, "enabled", "TRUE")
        sub(c, "duration", int(round(meta["dur"] * fps)))
        rate_el(c, fps)
        sub(c, "start", st); sub(c, "end", en); sub(c, "in", 0); sub(c, "out", en - st)
        if path in files_done:
            sub(c, "file", id=files_done[path])
        else:
            fid = "file-%d" % (len(files_done) + 1)
            files_done[path] = fid
            file_el(c, fid, path, fps, meta, kind == "video")
        if kind == "audio":
            st_el = sub(c, "sourcetrack"); sub(st_el, "mediatype", "audio"); sub(st_el, "trackindex", 1)
            if db is not None:
                level_filter(c, db)
        return c

    if plan.get("video"):
        vt = sub(vid, "track")
        clip(vt, plan["video"], 0, kind="video")
    tracks = []
    if plan.get("voice"):
        t = sub(aud, "track"); tracks.append(t)
        clip(t, plan["voice"]["file"], plan["voice"].get("t", 0), db=plan["voice"].get("db", 0), name="ГОЛОС")
    if plan.get("music"):
        t = sub(aud, "track"); tracks.append(t)
        clip(t, plan["music"]["file"], plan["music"].get("t", 0), db=plan["music"].get("db", -22), name="МУЗЫКА",
             length=plan["music"].get("len"))
    # звуки раскладываем по дорожкам без наложений
    lanes = []
    for s in sorted(plan.get("sfx", []), key=lambda s: s["t"]):
        d = probe(s["file"])["dur"]
        for li, (tr, busy_until) in enumerate(lanes):
            if s["t"] >= busy_until:
                lanes[li] = (tr, s["t"] + d); break
        else:
            tr = sub(aud, "track"); lanes.append((tr, s["t"] + d)); li = len(lanes) - 1
        clip(lanes[li][0], s["file"], s["t"], db=s.get("db", -6), name=s.get("name"))
    sub(seq, "duration", total[0])
    ET.indent(root) if hasattr(ET, "indent") else None
    with open(out, "wb") as f:
        f.write(b'<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE xmeml>\n')
        f.write(ET.tostring(root, encoding="utf-8"))
    return out, n[0]


def main(a):
    if not a or a[0] in ("-h", "--help"):
        print(__doc__); return
    if a[0] == "read":
        d = read(a[1])
        if "--json" in a:
            json.dump(d, open(a[a.index("--json") + 1], "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print(summary(d))
    elif a[0] == "write":
        plan = json.load(open(a[1], encoding="utf-8"))
        print(write(plan, a[2]))
    else:
        print(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
