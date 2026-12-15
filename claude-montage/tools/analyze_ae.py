#!/usr/bin/env python3
"""analyze_ae.py — разбор монтажа из JSON («AE — выгрузить монтаж для Claude»).

  python3 analyze_ae.py проект.claude.json [--comp "Имя"] [--md разбор.md]

Печатает то, что Claude отвечает на шаге 4 гайда: длительность, fps, шрифты и кегли,
цвета, эффекты, ритм склеек, типовые анимации с изингами, экспрешены, звук, таймлайн.
"""
import json, sys, os, re
from collections import Counter, defaultdict


def walk(props, path=""):
    for p in props or []:
        here = path + "/" + p.get("n", "?")
        yield here, p
        if "c" in p:
            yield from walk(p["c"], here)


def fmt_t(t):
    sg = "-" if t < 0 else ""
    t = abs(t)
    return "%s%d:%05.2f" % (sg, int(t // 60), t % 60)


def hexcol(c):
    try:
        return "#%02X%02X%02X" % tuple(int(round(max(0, min(1, x)) * 255)) for x in c[:3])
    except Exception:
        return str(c)


def main_comp(d, name=None):
    comps = d["comps"]
    if name:
        for c in comps:
            if c["name"] == name or str(c["id"]) == str(name):
                return c
        sys.exit("нет композиции " + name)
    top = [c for c in comps if not c["usedIn"] and c["layers"]]
    pool = top or comps
    return max(pool, key=lambda c: (c["dur"] >= 3, len(c["layers"]) * min(c["dur"], 120)))


def comp_tree(d, comp, depth=0, seen=None, out=None):
    seen = seen or set(); out = out if out is not None else []
    byid = {c["id"]: c for c in d["comps"]}
    out.append("  " * depth + "• %s  (%gс, %d слоёв)" % (comp["name"], comp["dur"], len(comp["layers"])))
    if comp["id"] in seen or depth > 4:
        return out
    seen.add(comp["id"])
    kids = []
    for l in comp["layers"]:
        if l.get("type") == "precomp" and l.get("srcId") in byid and l["srcId"] not in kids:
            kids.append(l["srcId"])
    for k in kids:
        comp_tree(d, byid[k], depth + 1, seen, out)
    return out


def analyze(d, comp_name=None):
    L = []
    c = main_comp(d, comp_name)
    byid = {x["id"]: x for x in d["comps"]}
    foot = {f["id"]: f for f in d["footage"]}
    L.append("# Разбор монтажа: %s" % os.path.basename(d.get("project") or "проект"))
    L.append("")
    L.append("**Главная композиция:** «%s» — %s, %g fps, %d×%d, слоёв %d" % (
        c["name"], fmt_t(c["dur"]), c["fps"], c["w"], c["h"], len(c["layers"])))
    L.append("Композиций в проекте: %d, исходников: %d (отсутствуют: %d)" % (
        len(d["comps"]), len(d["footage"]), sum(1 for f in d["footage"] if f.get("missing"))))
    L.append("")
    L.append("## Структура")
    L += comp_tree(d, c)
    L.append("")

    # ---- собрать все слои рекурсивно (с абсолютным временем) ----
    rows = []  # (abs_in, abs_out, depth, comp, layer)

    def collect(comp, off, depth, seen):
        if depth > 5:
            return
        for l in comp["layers"]:
            if "in" not in l:
                continue
            rows.append((off + l["in"], off + l["out"], depth, comp["name"], l))
            if l.get("type") == "precomp" and l.get("srcId") in byid and (l["srcId"], depth) not in seen:
                collect(byid[l["srcId"]], off + l.get("start", 0), depth + 1, seen | {(l["srcId"], depth)})

    collect(c, 0, 0, set())

    # ---- текст ----
    texts = []
    for a, b, dep, cn, l in rows:
        if l.get("type") != "text":
            continue
        for path, p in walk(l.get("props")):
            if p.get("m") == "ADBE Text Document":
                vals = [p["v"]] if p.get("v") else [k["v"] for k in p.get("keys", []) if k.get("v")]
                for v in vals:
                    texts.append((a, b, l, v))
    if texts:
        L.append("## Типографика")
        st = Counter()
        for a, b, l, v in texts:
            key = (v.get("font"), round(v.get("fontSize") or 0), hexcol(v.get("fillColor")) if v.get("applyFill") else "-",
                   v.get("justification"), v.get("tracking"))
            st[key] += 1
        L.append("| шрифт | кегль | цвет | выравн. | трекинг | слоёв |")
        L.append("|---|---|---|---|---|---|")
        for (f, s, col, j, tr), n in st.most_common(12):
            L.append("| %s | %s | %s | %s | %s | %d |" % (f, s, col, j, tr, n))
        strokes = [v for _, _, _, v in texts if v.get("applyStroke")]
        if strokes:
            L.append("Обводка у %d текстов (толщина %s)" % (len(strokes), sorted(set(round(v.get("strokeWidth") or 0, 1) for v in strokes))))
        # позиция текста
        ys = []
        for a, b, l, v in texts:
            for path, p in walk(l.get("props")):
                if p.get("m") == "ADBE Position" and p.get("v"):
                    ys.append(p["v"][1])
        if ys:
            ys.sort()
            L.append("Позиция текста по Y (в своей композиции): медиана %d, разброс %d–%d из %d" % (ys[len(ys) // 2], ys[0], ys[-1], c["h"]))
        L.append("")

    # ---- эффекты ----
    fx = Counter(); fxparams = defaultdict(list)
    for a, b, dep, cn, l in rows:
        for path, p in walk(l.get("props")):
            if path.startswith("/Effects/") and path.count("/") == 2:
                fx[p["m"] + " — " + p["n"]] += 1
                if len(fxparams[p["m"]]) < 3:
                    vals = {q["n"]: q.get("v", "anim" if q.get("keys") else None) for q in p.get("c", []) if "c" not in q and (q.get("v") is not None or q.get("keys"))}
                    if vals:
                        fxparams[p["m"]].append(vals)
    if fx:
        L.append("## Эффекты (сколько раз)")
        for k, n in fx.most_common(30):
            L.append("- %s ×%d" % (k, n))
        L.append("")
        L.append("<details><summary>параметры эффектов (примеры)</summary>\n")
        for m, lst in fxparams.items():
            L.append("- **%s**: %s" % (m, json.dumps(lst[0], ensure_ascii=False)[:400]))
        L.append("\n</details>\n")

    # ---- анимации / изинги ----
    anim = defaultdict(list)
    for a, b, dep, cn, l in rows:
        for path, p in walk(l.get("props")):
            ks = p.get("keys")
            if not ks or len(ks) < 2:
                continue
            k0, k1 = ks[0], ks[1]
            dur = k1["t"] - k0["t"]
            inf_out = k0.get("eo", [[0, None]])[0][1] if k0.get("eo") else None
            inf_in = k1.get("ei", [[0, None]])[0][1] if k1.get("ei") else None
            anim[p["n"]].append(dict(dur=dur, n=len(ks), o=k0.get("o"), i=k1.get("i"), io=inf_out, ii=inf_in,
                                     v0=k0.get("v"), v1=k1.get("v"), layer=l["name"]))
    if anim:
        L.append("## Анимации (ключи)")
        L.append("| свойство | раз | длит. 1→2 ключ (медиана) | интерп. | влияние изинга out→in | пример значений |")
        L.append("|---|---|---|---|---|---|")
        for name, lst in sorted(anim.items(), key=lambda x: -len(x[1]))[:20]:
            ds = sorted(x["dur"] for x in lst)
            med = ds[len(ds) // 2]
            interp = Counter("%s→%s" % (x["o"], x["i"]) for x in lst).most_common(1)[0][0]
            infl = Counter("%s→%s" % (round(x["io"]) if x["io"] is not None else "-", round(x["ii"]) if x["ii"] is not None else "-") for x in lst).most_common(1)[0][0]
            ex = lst[0]
            exs = "%s → %s" % (json.dumps(ex["v0"], ensure_ascii=False)[:40], json.dumps(ex["v1"], ensure_ascii=False)[:40])
            L.append("| %s | %d | %.2fс (%d кадр.) | %s | %s | %s |" % (name, len(lst), med, round(med * c["fps"]), interp, infl, exs))
        L.append("")

    # ---- экспрешены ----
    ex = Counter()
    for a, b, dep, cn, l in rows:
        for path, p in walk(l.get("props")):
            if p.get("expr"):
                e = re.sub(r"\s+", " ", p["expr"]).strip()
                ex[(p["n"], e[:160])] += 1
    if ex:
        L.append("## Экспрешены")
        for (n, e), k in ex.most_common(15):
            L.append("- **%s** ×%d: `%s`" % (n, k, e.replace("`", "'")))
        L.append("")

    # ---- монтаж: склейки, ритм ----
    vis = [(a, b, l) for a, b, dep, cn, l in rows if dep == 0 and l.get("type") in ("video", "precomp", "still") and not l.get("hidden")]
    if vis:
        cuts = sorted(set(round(a, 2) for a, b, l in vis if a > 0.01))
        L.append("## Ритм (главная композиция)")
        lens = sorted(b - a for a, b, l in vis)
        L.append("Визуальных слоёв: %d, средняя длина %.2fс, медиана %.2fс; уникальных точек входа (склеек/появлений): %d → в среднем раз в %.2fс" % (
            len(vis), sum(lens) / len(lens), lens[len(lens) // 2], len(cuts), c["dur"] / max(1, len(cuts))))
        L.append("")

    # ---- адаптация / шум / цвет ----
    adj = [l for a, b, dep, cn, l in rows if l.get("type") == "adjustment"]
    if adj:
        L.append("Adjustment-слоёв: %d (%s)" % (len(adj), ", ".join(sorted(set(l["name"] for l in adj)))[:300]))
        L.append("")

    # ---- звук ----
    aud = [(a, b, l) for a, b, dep, cn, l in rows if l.get("type") == "audio" or (l.get("audio") and l.get("type") == "video" and not l.get("audioOff"))]
    if aud:
        L.append("## Звук в AE")
        seen_a = set()
        for a, b, l in sorted(aud, key=lambda x: x[0])[:60]:
            if (round(a, 2), l.get("src")) in seen_a:
                continue
            seen_a.add((round(a, 2), l.get("src")))
            lev = None
            for path, p in walk(l.get("props")):
                if p.get("m") == "ADBE Audio Levels":
                    lev = p.get("v") or ("anim" if p.get("keys") else None)
            L.append("- %s–%s  %s  уровень %s" % (fmt_t(a), fmt_t(b), l.get("src") or l["name"], lev))
        L.append("")

    # ---- таймлайн ----
    L.append("## Таймлайн главной композиции (сверху вниз = по времени)")
    L.append("| вход | выход | тип | слой | эффекты / анимации |")
    L.append("|---|---|---|---|---|")
    for l in sorted(c["layers"], key=lambda l: (l.get("in", 0), -l.get("i", 0))):
        if "in" not in l:
            continue
        feats = []
        for path, p in walk(l.get("props")):
            if path.startswith("/Effects/") and path.count("/") == 2:
                feats.append(p["n"])
            elif p.get("keys") and len(feats) < 8:
                feats.append(p["n"] + "⟿")
            elif p.get("expr"):
                feats.append(p["n"] + "{expr}")
        name = l["name"].replace("|", "/").replace("\u0003", " ")
        if l.get("hidden"):
            name += " (выкл)"
        L.append("| %s | %s | %s | %s | %s |" % (fmt_t(l["in"]), fmt_t(l["out"]), l.get("type"), name[:60],
                                                ", ".join(dict.fromkeys(feats))[:120]))
    L.append("")
    L.append("Шрифты проекта: " + ", ".join(d.get("fonts", [])))
    missing = [f for f in d["footage"] if f.get("missing")]
    if missing:
        L.append("")
        L.append("⚠ Нет файлов (%d): %s" % (len(missing), ", ".join(f["name"] for f in missing[:15])))
    return "\n".join(L)


if __name__ == "__main__":
    a = sys.argv[1:]
    if not a:
        print(__doc__); sys.exit()
    comp = md = None
    if "--comp" in a:
        i = a.index("--comp"); comp = a[i + 1]; del a[i:i + 2]
    if "--md" in a:
        i = a.index("--md"); md = a[i + 1]; del a[i:i + 2]
    d = json.load(open(a[0], encoding="utf-8"))
    text = analyze(d, comp)
    if md:
        open(md, "w", encoding="utf-8").write(text)
        print("записано", md)
    else:
        print(text)
