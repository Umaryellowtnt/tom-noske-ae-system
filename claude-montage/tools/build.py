#!/usr/bin/env python3
"""build.py — план → build.jsx → сборка в открытом AE → проверочные кадры.

  python3 build.py plan.json [--check 0,2.5,5 | --every 2] [--no-run] [--render out.mp4]

plan.json описан в ae/lib/plan.jsx (сцены, карточки, субтитры, вспышки, звук).
Можно добавить свой код: "extra_jsx": "путь/к/своему.jsx" — выполнится после плана, с доступом к M и comp.

Что делает:
  1. склеивает  var E = <план>  +  ae/lib/montage.jsx  +  ae/lib/plan.jsx  →  <папка плана>/build.jsx
  2. запускает его в AE (tools/ae.py), печатает отчёт и ошибки (NO FILE …)
  3. сохраняет кадры в <папка плана>/check/ и контакт-лист check/sheet.jpg — Claude смотрит его глазами
"""
import json, os, sys, subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import ae  # noqa


def make_jsx(plan_path):
    plan = json.load(open(plan_path, encoding="utf-8"))
    d = os.path.dirname(os.path.abspath(plan_path))
    # пути относительно папки плана
    def fix(v):
        if isinstance(v, str) and (v.startswith("./") or v.startswith("../")):
            return os.path.normpath(os.path.join(d, v))
        if isinstance(v, list):
            return [fix(x) for x in v]
        if isinstance(v, dict):
            return {k: fix(x) for k, x in v.items()}
        return v
    plan = fix(plan)
    # субтитры можно дать файлом
    if isinstance(plan.get("subs", {}).get("words"), str):
        plan["subs"]["words"] = json.load(open(plan["subs"]["words"], encoding="utf-8"))
    lib = open(os.path.join(ROOT, "ae", "lib", "montage.jsx"), encoding="utf-8").read()
    drv = open(os.path.join(ROOT, "ae", "lib", "plan.jsx"), encoding="utf-8").read()
    extra = ""
    if plan.get("extra_jsx"):
        extra = open(plan["extra_jsx"], encoding="utf-8").read()
    js = ("var E = " + json.dumps(plan, ensure_ascii=True) + ";\n" + lib + "\n" + drv +
          "\nvar __r = M.buildPlan(E);\nvar comp = M.findComp(E.comp.name);\n" + extra + "\n__r;\n")
    out = os.path.join(d, "build.jsx")
    open(out, "w", encoding="utf-8").write(js)
    return out, plan, d


def main(a):
    if not a or a[0] in ("-h", "--help"):
        print(__doc__); return
    jsx, plan, d = make_jsx(a[0])
    print("build.jsx:", jsx)
    if "--no-run" in a:
        return
    res = ae.run_file(jsx)
    if not res.get("ok"):
        print("ОШИБКА в AE:", res.get("error"), "строка", res.get("line"))
        sys.exit(1)
    r = res["result"]
    print("собрано: «%s», слоёв %s, %.2f с" % (r["comp"], r["layers"], r["dur"]))
    for m in r.get("log", []):
        print("  ⚠", m)
    name = plan["comp"]["name"]
    times = None
    if "--check" in a:
        times = [float(x) for x in a[a.index("--check") + 1].split(",")]
    elif "--every" in a or "--render" not in a:
        ev = float(a[a.index("--every") + 1]) if "--every" in a else 2.0
        dur = float(plan["comp"].get("dur") or r["dur"])
        times = [round(i * ev, 2) for i in range(int(dur / ev) + 1)]
    if times:
        chk = os.path.join(d, "check")
        os.makedirs(chk, exist_ok=True)
        for f in os.listdir(chk):
            if f.endswith(".png"):
                os.remove(os.path.join(chk, f))
        ae.main(["frames", name, chk] + [str(t) for t in times])
        from PIL import Image, ImageDraw
        ims = sorted(f for f in os.listdir(chk) if f.endswith(".png"))
        if ims:
            th = []
            for f in ims:
                im = Image.open(os.path.join(chk, f)).convert("RGB"); im.thumbnail((270, 480))
                ImageDraw.Draw(im).text((6, 6), f[2:-4], fill=(255, 255, 0))
                th.append(im)
            cols = min(6, len(th)); rows = (len(th) + cols - 1) // cols
            w, h = th[0].size
            S = Image.new("RGB", (cols * w, rows * h), (20, 20, 20))
            for i, im in enumerate(th):
                S.paste(im, ((i % cols) * w, (i // cols) * h))
            S.save(os.path.join(chk, "sheet.jpg"), quality=85)
            print("контакт-лист:", os.path.join(chk, "sheet.jpg"))
    if "--render" in a:
        out = os.path.abspath(a[a.index("--render") + 1])
        ae.main(["render", name, out])


if __name__ == "__main__":
    main(sys.argv[1:])
