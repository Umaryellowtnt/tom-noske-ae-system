#!/usr/bin/env python3
"""words.py — голос → тайминги слов → вырезка пауз и дублей.

  python3 words.py голос.m4a [--out папка] [--script сценарий.txt] [--pause 0.35] [--model large-v3-turbo]

Результат в папке (по умолчанию рядом с голосом, «<имя>_words/»):
  words.json      [[начало, конец, "слово"], ...] — по исходному файлу
  keep.json       куски, которые оставляем [[from, to], ...] (паузы ужаты, дубли выкинуты)
  words_cut.json  тайминги слов уже в смонтированном голосе (их и использует сборка AE)
  voice_cut.wav   смонтированный голос (если не --no-audio)
  report.txt      что вырезано и почему

Дубли: если фраза сказана несколько раз подряд, остаётся ПОСЛЕДНИЙ дубль (обычно он чище).
С --script сверяется со сценарием: оставляет те дубли, что ближе к тексту сценария.
"""
import json, os, re, sys, difflib

HERE = os.path.dirname(os.path.abspath(__file__))


def norm(w):
    return re.sub(r"[^\wё]+", "", w.lower().replace("ё", "е"))


def transcribe(path, model_name="large-v3-turbo", lang="ru"):
    from faster_whisper import WhisperModel
    names = {"large-v3-turbo": "mobiuslabsgmbh/faster-whisper-large-v3-turbo"}
    m = WhisperModel(names.get(model_name, model_name), device="cpu", compute_type="int8")
    segs, info = m.transcribe(path, language=lang, word_timestamps=True, vad_filter=False,
                              condition_on_previous_text=False, beam_size=5)
    words = []
    for s in segs:
        for w in s.words or []:
            t = w.word.strip()
            if t:
                words.append([round(w.start, 3), round(w.end, 3), t])
    return words


def sentences(words):
    """Режем поток слов на фразы по паузам > 0.6 с или по знакам конца."""
    out, cur = [], []
    for i, w in enumerate(words):
        cur.append(i)
        nxt = words[i + 1] if i + 1 < len(words) else None
        if nxt is None or nxt[0] - w[1] > 0.6 or re.search(r"[.!?…]$", w[2]):
            out.append(cur); cur = []
    return out


def text_of(words, idx):
    return " ".join(norm(words[i][2]) for i in idx)


def drop_retakes(words, script=None):
    """Возвращает множество индексов слов, которые выкидываем как дубли."""
    sents = sentences(words)
    drop = set(); reasons = []
    script_n = " ".join(norm(x) for x in script.split()) if script else None
    i = 0
    while i < len(sents):
        a = text_of(words, sents[i])
        # ищем следующие 1–3 фразы, которые начинаются так же (повтор/переговор)
        group = [i]
        for j in range(i + 1, min(i + 4, len(sents))):
            b = text_of(words, sents[j])
            if not a or not b:
                break
            head = min(len(a.split()), len(b.split()), 4)
            same_start = a.split()[:head] == b.split()[:head] and head >= 2
            sim = difflib.SequenceMatcher(None, a, b).ratio()
            if same_start or sim > 0.7:
                group.append(j)
            else:
                break
        if len(group) > 1:
            if script_n:
                best = max(group, key=lambda g: difflib.SequenceMatcher(None, text_of(words, sents[g]), script_n).find_longest_match(0, len(text_of(words, sents[g])), 0, len(script_n)).size)
            else:
                best = group[-1]
            for g in group:
                if g != best:
                    drop.update(sents[g])
                    reasons.append("дубль: «%s» (оставлен: «%s»)" % (
                        " ".join(words[k][2] for k in sents[g]), " ".join(words[k][2] for k in sents[best])))
            i = group[-1] + 1
        else:
            # одиночные слова-повторы «я я», «это это»
            idx = sents[i]
            for a1, b1 in zip(idx, idx[1:]):
                if norm(words[a1][2]) and norm(words[a1][2]) == norm(words[b1][2]):
                    drop.add(a1); reasons.append("повтор слова «%s» в %.2f" % (words[a1][2], words[a1][0]))
            i += 1
    # слова-паразиты в одиночку
    for k, w in enumerate(words):
        if norm(w[2]) in ("эээ", "ээ", "ммм", "мм", "э", "эм", "ам") and k not in drop:
            drop.add(k); reasons.append("паразит «%s» в %.2f" % (w[2], w[0]))
    return drop, reasons


def keep_ranges(words, drop, pause=0.35, pad=0.06, total=None):
    """Куски исходника, которые оставляем: слова + не больше `pause` тишины между ними."""
    kept = [w for k, w in enumerate(words) if k not in drop]
    ranges = []
    for w in kept:
        a, b = max(0, w[0] - pad), w[1] + pad
        if total:
            b = min(b, total)
        if ranges and a - ranges[-1][1] <= pause:
            ranges[-1][1] = max(ranges[-1][1], b)
        elif ranges:
            # пауза длиннее нормы: оставляем ровно `pause` тишины
            gap_keep = pause / 2
            ranges[-1][1] = min(ranges[-1][1] + gap_keep, a)
            ranges.append([max(a - gap_keep, ranges[-1][1]), b])
        else:
            ranges.append([a, b])
    return [[round(a, 3), round(b, 3)] for a, b in ranges], kept


def remap(kept, ranges):
    out, acc = [], 0.0
    ri = 0
    starts = []
    for a, b in ranges:
        starts.append(acc); acc += b - a
    for w in kept:
        while ri < len(ranges) - 1 and w[0] >= ranges[ri][1]:
            ri += 1
        a, b = ranges[ri]
        out.append([round(starts[ri] + (w[0] - a), 3), round(starts[ri] + (min(w[1], b) - a), 3), w[2]])
    return out, acc


def write_audio(src, ranges, dst):
    import av, numpy as np
    c = av.open(src)
    st = c.streams.audio[0]
    rate = st.rate
    chunks = []
    resampler = av.AudioResampler(format="s16", layout="mono" if st.channels == 1 else "stereo", rate=rate)
    for fr in c.decode(st):
        for f2 in resampler.resample(fr):
            chunks.append(f2.to_ndarray())
    pcm = np.concatenate(chunks, axis=1)  # (channels, samples) interleaved for packed
    pcm = pcm.reshape(-1, st.channels if st.channels <= 2 else 2)
    fade = int(rate * 0.008)
    parts = []
    for a, b in ranges:
        seg = pcm[int(a * rate):int(b * rate)].astype(np.float32)
        if len(seg) > 2 * fade:
            ramp = np.linspace(0, 1, fade)[:, None]
            seg[:fade] *= ramp; seg[-fade:] *= ramp[::-1]
        parts.append(seg)
    out = np.concatenate(parts).clip(-32768, 32767).astype(np.int16)
    import wave
    w = wave.open(dst, "wb")
    w.setnchannels(out.shape[1]); w.setsampwidth(2); w.setframerate(rate)
    w.writeframes(out.tobytes()); w.close()


def main(a):
    if not a or a[0] in ("-h", "--help"):
        print(__doc__); return
    src = os.path.abspath(a[0])
    opt = lambda k, d=None: a[a.index(k) + 1] if k in a else d
    out = opt("--out") or os.path.splitext(src)[0] + "_words"
    os.makedirs(out, exist_ok=True)
    pause = float(opt("--pause", 0.35))
    script = open(opt("--script"), encoding="utf-8").read() if opt("--script") else None
    wj = os.path.join(out, "words.json")
    if os.path.exists(wj) and "--retranscribe" not in a:
        words = json.load(open(wj, encoding="utf-8"))
        print("беру готовый", wj)
    else:
        print("распознаю речь (faster-whisper %s)…" % opt("--model", "large-v3-turbo"))
        words = transcribe(src, opt("--model", "large-v3-turbo"))
        json.dump(words, open(wj, "w", encoding="utf-8"), ensure_ascii=False)
    import av
    total = float(av.open(src).duration) / 1e6
    drop, reasons = drop_retakes(words, script) if "--keep-retakes" not in a else (set(), [])
    ranges, kept = keep_ranges(words, drop, pause=pause, total=total)
    cut, dur = remap(kept, ranges)
    json.dump(ranges, open(os.path.join(out, "keep.json"), "w"), ensure_ascii=False)
    json.dump(cut, open(os.path.join(out, "words_cut.json"), "w", encoding="utf-8"), ensure_ascii=False)
    rep = ["исходник %.2f с → после монтажа %.2f с (вырезано %.2f с)" % (total, dur, total - dur),
           "слов: %d, выкинуто: %d, кусков: %d" % (len(words), len(drop), len(ranges)), ""] + reasons
    rep += ["", "ТЕКСТ ПОСЛЕ МОНТАЖА:", " ".join(w[2] for w in cut)]
    open(os.path.join(out, "report.txt"), "w", encoding="utf-8").write("\n".join(rep))
    if "--no-audio" not in a:
        write_audio(src, ranges, os.path.join(out, "voice_cut.wav"))
    print("\n".join(rep[:3] + reasons[:30]))
    print("→", out)


if __name__ == "__main__":
    main(sys.argv[1:])
