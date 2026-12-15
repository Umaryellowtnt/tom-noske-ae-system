#!/usr/bin/env python3
"""intake.py — шаг 4 гайда одной командой: Claude разбирает папку проекта.

  python3 intake.py init  <папка>      создать структуру папок + ЗАДАЧА.txt (для нового заказа)
  python3 intake.py check <папка>      чек-лист «перед стартом»: чего не хватает
  python3 intake.py run   <папка>      разобрать всё, что лежит в папке → <папка>/_claude/РАЗБОР.md

Что разбирается автоматически:
  эталон *.mp4/*.mov     → длительность, fps, склейки, контакт-лист кадров
  *.xml (Premiere)       → тайминги, клипы, звуки с уровнями относительно голоса
  *.claude.json (AE)     → шрифты/кегли/цвета, эффекты, анимации с изингами, экспрешены
  *.aep без json         → открывается в AE и выгружается (если AE свободен)
  голос *.m4a/*.wav/*.mp3 → слова с таймингами, вырезка пауз и дублей
  *.txt                  → задача / сценарий
  шрифты *.ttf/*.otf     → проверка, установлены ли
"""
import json, os, sys, glob, subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

DIRS = ["00_эталон", "01_монтаж", "02_исходники", "03_голос", "04_шрифты", "05_пресеты", "06_звуки"]
TASK = """ЗАДАЧА ДЛЯ CLAUDE (заполни и сохрани)

Что за ролик: [рилс / реклама / интеграция …], для кого: [клиент]
Эталон: 00_эталон/[файл.mp4] — делаем В ЭТОМ ЖЕ СТИЛЕ
Голос: 03_голос/[файл] (целиком, с дублями — Claude вырежет)
Сценарий: ниже или файл [сценарий.txt]
Формат: 1080×1920, 25 fps, длительность ~[NN] с

Что важно: [шрифт, цвета, где субтитры, что клиент НЕ любит]
Звуки: только на ключевых моментах, тише голоса (−6 дБ и ниже)

СЦЕНАРИЙ:

"""
VIDEO = (".mp4", ".mov", ".m4v")
AUDIO = (".m4a", ".wav", ".mp3", ".aac", ".aif", ".aiff")


def files(root, exts, skip=("_claude",)):
    out = []
    for dp, dn, fn in os.walk(root):
        dn[:] = [d for d in dn if d not in skip and not d.startswith(".") and "Auto-Save" not in d]
        for f in fn:
            if f.lower().endswith(exts) and not f.startswith("."):
                out.append(os.path.join(dp, f))
    return sorted(out)


def installed_fonts():
    try:
        out = subprocess.run(["system_profiler", "SPFontsDataType", "-detailLevel", "mini"], capture_output=True, text=True, timeout=120).stdout
    except Exception:
        return ""
    return out.lower()


def init(root):
    os.makedirs(root, exist_ok=True)
    for d in DIRS:
        os.makedirs(os.path.join(root, d), exist_ok=True)
    t = os.path.join(root, "ЗАДАЧА.txt")
    if not os.path.exists(t):
        open(t, "w", encoding="utf-8").write(TASK)
    print("готово:", root)
    for d in DIRS:
        print("  ", d)
    print("   ЗАДАЧА.txt")


def check(root):
    ok = lambda b: "✓" if b else "✕"
    vids = files(root, VIDEO)
    ref = [v for v in vids if "эталон" in v.lower() or "/00_" in v]
    xml = files(root, (".xml",))
    js = files(root, (".claude.json",))
    aep = files(root, (".aep",))
    voice = [a for a in files(root, AUDIO) if "/06_" not in a and "звук" not in a.lower()]
    txt = [t for t in files(root, (".txt",)) if "report" not in t.lower()]
    fonts = files(root, (".ttf", ".otf"))
    rows = [(bool(ref or vids), "Есть эталон mp4", (ref or vids)[:1]),
            (bool(xml or js or aep), "Выгружен монтаж (XML из Premiere / JSON или AEP из AE)", (xml + js + aep)[:3]),
            (bool(voice), "Голос", voice[:2]),
            (any("[" not in open(t, encoding="utf-8", errors="replace").read()[:600] for t in txt), "Задача написана текстом (без [пустых полей])", txt[:2]),
            (True, "Шрифты: %d файлов в папке" % len(fonts), [])]
    for b, name, ex in rows:
        print(ok(b), name, ("— " + ", ".join(os.path.relpath(e, root) for e in ex)) if ex else "")
    try:
        import ae
        r = ae.run_code("app.preferences.getPrefAsLong('Main Pref Section','Pref_SCRIPTING_FILE_NETWORK_SECURITY')")
        print(ok(r.get("ok") and r.get("result") == 1), "AE открыт, скриптам разрешена запись")
    except SystemExit as e:
        print("✕ AE:", e)
    return rows


def run(root):
    out = os.path.join(root, "_claude")
    os.makedirs(out, exist_ok=True)
    R = ["# Разбор проекта «%s»" % os.path.basename(root.rstrip("/")), ""]
    import frames
    # эталон
    vids = files(root, VIDEO)
    vids = [v for v in vids if "/02_" not in v] or vids
    for v in vids[:3]:
        i = frames.info(v)
        R.append("## Эталон: %s" % os.path.relpath(v, root))
        R.append("%.2f с, %s fps, %s×%s, звук: %s" % (i.get("dur") or 0, i.get("fps"), i.get("w"), i.get("h"), i.get("audio")))
        c = frames.cuts(v)
        if c:
            R.append("Склеек: %d → кадр в среднем %.2f с. Таймкоды: %s" % (len(c), (i["dur"] or 0) / (len(c) + 1), ", ".join("%.2f" % t for t, _ in c[:60])))
        sh = os.path.join(out, "эталон_%s.jpg" % os.path.splitext(os.path.basename(v))[0])
        frames.sheet(v, sh, every=max(0.5, (i.get("dur") or 30) / 48))
        R.append("Контакт-лист: %s" % sh)
        R.append("")
    # premiere
    import premiere_xml
    for x in files(root, (".xml",)):
        try:
            d = premiere_xml.read(x)
        except Exception as e:
            R.append("XML %s не прочитан: %s" % (x, e)); continue
        json.dump(d, open(os.path.join(out, os.path.basename(x) + ".json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        R.append("## Premiere: %s" % os.path.relpath(x, root))
        R.append("```\n" + premiere_xml.summary(d) + "\n```")
        R.append("")
    # AE
    import analyze_ae
    jsons = files(root, (".claude.json",))
    if not jsons:
        for a in [p for p in files(root, (".aep",)) if "auto-save" not in p.lower()][:2]:
            try:
                import ae
                st = ae.run_code("({dirty: app.project.dirty, n: app.project.numItems, f: app.project.file ? app.project.file.fsName : ''})")
                if st.get("ok") and st["result"]["dirty"] and st["result"]["n"] > 0:
                    R.append("⚠ %s не выгружен: в AE открыт несохранённый проект" % os.path.basename(a)); continue
                ae.main(["export", a])
                ae.main(["close", "--discard"])
            except SystemExit as e:
                R.append("⚠ %s не выгружен: %s" % (os.path.basename(a), e))
        jsons = files(root, (".claude.json",))
    for j in jsons:
        d = json.load(open(j, encoding="utf-8"))
        R.append(analyze_ae.analyze(d).replace("# Разбор монтажа", "## AE"))
        R.append("")
    # голос
    import words
    voices = [a for a in files(root, AUDIO) if "/06_" not in a and "звук" not in a.lower() and "_words" not in a]
    for vfile in voices[:2]:
        R.append("## Голос: %s" % os.path.relpath(vfile, root))
        wd = os.path.join(out, os.path.splitext(os.path.basename(vfile))[0] + "_words")
        script = [t for t in files(root, (".txt",)) if "задач" in t.lower() or "сценар" in t.lower()]
        args = [vfile, "--out", wd] + (["--script", script[0]] if script else [])
        words.main(args)
        R.append(open(os.path.join(wd, "report.txt"), encoding="utf-8").read())
        R.append("Файлы: %s/words_cut.json, voice_cut.wav" % wd)
        R.append("")
    # задача
    for t in [t for t in files(root, (".txt",)) if "report" not in t.lower()]:
        R.append("## Текст: %s" % os.path.relpath(t, root))
        R.append(open(t, encoding="utf-8", errors="replace").read()[:4000])
        R.append("")
    # шрифты
    fonts = files(root, (".ttf", ".otf"))
    if fonts:
        inst = installed_fonts()
        R.append("## Шрифты в папке")
        for f in fonts:
            base = os.path.splitext(os.path.basename(f))[0].lower()
            R.append("- %s %s" % (os.path.basename(f), "✓ установлен" if base.split("-")[0] in inst else "✕ не установлен — открой файл и нажми «Установить»"))
    p = os.path.join(out, "РАЗБОР.md")
    open(p, "w", encoding="utf-8").write("\n".join(R))
    print("→", p)


if __name__ == "__main__":
    a = sys.argv[1:]
    if len(a) < 2:
        print(__doc__); sys.exit()
    {"init": init, "check": check, "run": run}[a[0]](os.path.abspath(a[1]))
