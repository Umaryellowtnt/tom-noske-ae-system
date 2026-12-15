#!/usr/bin/env python3
"""ae.py — Claude управляет открытым After Effects напрямую, без MCP.

JSX запускается в работающем AE через osascript (DoScriptFile). Ответ скрипта
(значение последнего выражения или ошибка с номером строки) возвращается в терминал.

Команды:
  ae.py ping                          версия AE, открытый проект, разрешена ли запись файлов
  ae.py run  build.jsx [--json]       выполнить JSX-файл
  ae.py eval "app.project.numItems"   выполнить строчку JSX
  ae.py open  проект.aep              открыть проект (откажет, если текущий не сохранён)
  ae.py save  [новый_путь.aep]        сохранить (или сохранить копией)
  ae.py close [--discard]             закрыть проект (--discard — без сохранения, только если ничего не правили)
  ae.py export [проект.aep] [--out f] выгрузить монтаж в JSON (скрипт «AE — выгрузить монтаж для Claude»)
  ae.py comps                         список композиций
  ae.py frame "Комп" 3.5 out.png      кадр композиции в PNG (секунды)
  ae.py frames "Комп" out_dir 0 1.5 3 несколько кадров для проверки
  ae.py render "Комп" out.mp4         рендер через Render Queue (H.264, если есть шаблон)

AE выбирается автоматически (запущенная версия); принудительно: AE_APP="Adobe After Effects 2026".
"""
import json, os, subprocess, sys, tempfile, time, uuid

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
EXPORTER = os.path.join(ROOT, "ae", "AE — выгрузить монтаж для Claude.jsx")
TMP = os.path.join(tempfile.gettempdir(), "claude-ae")
os.makedirs(TMP, exist_ok=True)


def ae_app():
    if os.environ.get("AE_APP"):
        return os.environ["AE_APP"]
    ps = subprocess.run(["ps", "-axo", "comm"], capture_output=True, text=True).stdout
    for line in ps.splitlines():
        if line.endswith("/Contents/MacOS/After Effects") and "/Applications/" in line:
            return line.split("/Applications/")[1].split("/")[0]  # "Adobe After Effects 2026"
    sys.exit("After Effects не запущен. Открой AE и повтори (гайд: «AE должен быть открыт»).")


def jstr(s):
    return json.dumps(s, ensure_ascii=True)


HARNESS = r"""
(function(){
  var __out = new File(%(out)s); __out.encoding = "UTF-8";
  function __ser(v, d){ d = d || 0; if (d > 6) return '"…"';
    if (v === null || v === undefined) return "null";
    var t = typeof v;
    if (t === "number") return isFinite(v) ? String(v) : "null";
    if (t === "boolean") return v ? "true" : "false";
    if (t === "string") { var s = ""; for (var i=0;i<v.length;i++){ var c=v.charCodeAt(i);
        if (c==34) s+='\\"'; else if (c==92) s+='\\\\'; else if (c<32) s+='\\u'+('000'+c.toString(16)).slice(-4); else s+=v.charAt(i);} return '"'+s+'"'; }
    if (v instanceof Array) { var a=[]; for (var j=0;j<v.length;j++) a.push(__ser(v[j], d+1)); return "["+a.join(",")+"]"; }
    if (t === "object") { if (v.reflect && v.name !== undefined && v.typeName) return __ser(String(v.typeName)+": "+v.name);
        var p=[]; for (var k in v) { try { if (typeof v[k] !== "function") p.push(__ser(k)+":"+__ser(v[k], d+1)); } catch(e){} } return "{"+p.join(",")+"}"; }
    return __ser(String(v));
  }
  var __r;
  try {
    %(globals)s
    __r = $.evalFile(new File(%(target)s));
    __out.open("w"); __out.write('{"ok":true,"result":' + __ser(__r) + '}'); __out.close();
  } catch (e) {
    __out.open("w"); __out.write('{"ok":false,"error":' + __ser(String(e)) + ',"line":' + (e.line||0) + ',"file":' + __ser(String(e.fileName||"")) + '}'); __out.close();
  }
})();
"""


def with_bom(path):
    """ExtendScript корректно читает кириллицу в .jsx только с UTF-8 BOM — делаем копию с BOM."""
    raw = open(path, "rb").read()
    if raw.startswith(b"\xef\xbb\xbf"):
        return path
    dst = os.path.join(TMP, uuid.uuid4().hex + ".jsx")
    open(dst, "wb").write(b"\xef\xbb\xbf" + raw)
    return dst


def run_file(path, globals_=None, timeout=1800):
    path = os.path.abspath(path)
    if not os.path.exists(path):
        sys.exit("нет файла " + path)
    target = with_bom(path)
    out = os.path.join(TMP, uuid.uuid4().hex + ".out.json")
    g = "".join("$.global.%s = %s;\n" % (k, json.dumps(v, ensure_ascii=True)) for k, v in (globals_ or {}).items())
    wrapper = os.path.join(TMP, uuid.uuid4().hex + ".wrap.jsx")
    open(wrapper, "wb").write(b"\xef\xbb\xbf" + (HARNESS % dict(out=jstr(out), target=jstr(target), globals=g)).encode("utf-8"))
    app = ae_app()
    p = subprocess.run(
        ["osascript", "-e", "on run argv", "-e", "with timeout of %d seconds" % timeout,
         "-e", 'tell application "%s" to DoScriptFile (item 1 of argv)' % app.replace('"', ''),
         "-e", "end timeout", "-e", "end run", wrapper],
        capture_output=True, text=True)
    if p.returncode != 0:
        msg = p.stderr.strip()
        if "-1743" in msg or "not allowed" in msg.lower():
            msg += "\n→ Разреши Терминалу/Claude управлять After Effects: System Settings > Privacy & Security > Automation."
        sys.exit("osascript: " + msg)
    for _ in range(50):  # DoScriptFile синхронный, но файл может дописываться
        if os.path.exists(out):
            break
        time.sleep(0.1)
    if not os.path.exists(out):
        return {"ok": False, "error": "скрипт не вернул ответ (диалог в AE? проверь окно AE)"}
    res = json.load(open(out, encoding="utf-8"))
    for f in (out, wrapper) + ((target,) if target != path else ()):
        try:
            os.remove(f)
        except OSError:
            pass
    return res


def run_code(code, **kw):
    f = os.path.join(TMP, uuid.uuid4().hex + ".snip.jsx")
    open(f, "w", encoding="utf-8").write(code)
    try:
        return run_file(f, **kw)
    finally:
        os.remove(f)


def need(res):
    if not res.get("ok"):
        sys.exit("Ошибка AE: %s (строка %s)" % (res.get("error"), res.get("line")))
    return res.get("result")


FIND_COMP = r"""
function __comp(name){ for (var i=1;i<=app.project.numItems;i++){ var it=app.project.item(i);
  if (it instanceof CompItem && (it.name===name || String(it.id)===String(name))) return it; }
  throw new Error("нет композиции " + name); }
"""


def main(a):
    if not a or a[0] in ("-h", "--help", "help"):
        print(__doc__); return
    cmd = a[0]
    if cmd == "ping":
        r = need(run_code("""({ae: app.version, project: app.project.file ? app.project.file.fsName : null,
            unsaved: app.project.dirty, items: app.project.numItems,
            active: app.project.activeItem ? app.project.activeItem.name : null,
            scriptsCanWrite: app.preferences.getPrefAsLong("Main Pref Section","Pref_SCRIPTING_FILE_NETWORK_SECURITY") == 1})"""))
        r["app"] = ae_app()
        print(json.dumps(r, ensure_ascii=False, indent=1))
        if not r.get("scriptsCanWrite"):
            print("⚠ Включи AE > Settings > Scripting & Expressions > Allow Scripts to Write Files and Access Network")
    elif cmd == "run":
        res = run_file(a[1])
        print(json.dumps(res, ensure_ascii=False, indent=None if "--json" in a else 1))
        if not res.get("ok"):
            sys.exit(1)
    elif cmd == "eval":
        res = run_code(a[1])
        print(json.dumps(res, ensure_ascii=False))
        if not res.get("ok"):
            sys.exit(1)
    elif cmd == "open":
        p = os.path.abspath(a[1])
        print(need(run_code("""if (app.project.dirty && app.project.numItems > 0) throw new Error("в AE открыт несохранённый проект — сохрани его или закрой сам");
            app.open(new File(%s)); app.project.file.fsName;""" % jstr(p))))
    elif cmd == "close":
        # --discard: закрыть без сохранения (только если ты сам ничего не менял — например, проект открыт для выгрузки)
        mode = "DO_NOT_SAVE_CHANGES" if "--discard" in a else "PROMPT_TO_SAVE_CHANGES"
        print(need(run_code("app.project.close(CloseOptions.%s); 'closed';" % mode)))
    elif cmd == "save":
        if len(a) > 1:
            print(need(run_code("app.project.save(new File(%s)); app.project.file.fsName;" % jstr(os.path.abspath(a[1])))))
        else:
            print(need(run_code("app.project.save(); app.project.file.fsName;")))
    elif cmd == "export":
        rest = [x for x in a[1:]]
        out = None
        if "--out" in rest:
            i = rest.index("--out"); out = os.path.abspath(rest[i + 1]); del rest[i:i + 2]
        if rest:
            main(["open", rest[0]])
        g = {"CLAUDE_QUIET": True}
        if out:
            g["CLAUDE_EXPORT_OUT"] = out
        res = run_file(EXPORTER, globals_=g)
        need(res)
        print(need(run_code("$.global.CLAUDE_EXPORT_RESULT")))
    elif cmd == "comps":
        r = need(run_code("""var o=[]; for (var i=1;i<=app.project.numItems;i++){ var c=app.project.item(i);
            if (c instanceof CompItem) o.push([c.id, c.name, c.width+"x"+c.height, Math.round(c.frameRate*100)/100, Math.round(c.duration*100)/100, c.numLayers, c.usedIn.length]); } o;"""))
        print("id | имя | размер | fps | длит | слоёв | вложена")
        for row in r:
            print(" | ".join(str(x) for x in row))
    elif cmd in ("frame", "frames"):
        comp = a[1]
        if cmd == "frame":
            pairs = [(float(a[2]), os.path.abspath(a[3]))]
        else:
            d = os.path.abspath(a[2]); os.makedirs(d, exist_ok=True)
            pairs = [(float(t), os.path.join(d, "f_%07.2f.png" % float(t))) for t in a[3:]]
        code = FIND_COMP + "var c=__comp(%s); var o=[];" % jstr(comp)
        for t, p in pairs:
            code += "c.saveFrameToPng(%f, new File(%s)); o.push(%s);" % (t, jstr(p), jstr(p))
        code += "o;"
        need(run_code(code))
        for t, p in pairs:  # saveFrameToPng асинхронный — ждём, пока файл допишется (размер перестал расти)
            last = -1
            for _ in range(1200):
                sz = os.path.getsize(p) if os.path.exists(p) else 0
                if sz > 0 and sz == last:
                    break
                last = sz
                time.sleep(0.15)
            print(p if os.path.exists(p) else "НЕ ПОЯВИЛСЯ " + p)
    elif cmd == "render":
        comp, out = a[1], os.path.abspath(a[2])
        code = FIND_COMP + """
        var c=__comp(%s); var rq=app.project.renderQueue;
        for (var i=rq.numItems;i>=1;i--) if (rq.item(i).status===RQItemStatus.QUEUED) rq.item(i).render=false;
        var it=rq.items.add(c); var om=it.outputModule(1); var used="default";
        var names=om.templates; var want=["H.264 - Match Render Settings - 15 Mbps","H.264 - Match Render Settings - 40 Mbps","H.264"];
        for (var w=0; w<want.length && used==="default"; w++) for (var n=0;n<names.length;n++) if (names[n].indexOf(want[w])===0){ om.applyTemplate(names[n]); used=names[n]; break; }
        om.file=new File(%s); rq.render(); [used, om.file.fsName];""" % (jstr(comp), jstr(out))
        print(need(run_code(code, timeout=7200)))
    else:
        sys.exit("неизвестная команда: " + cmd + "\n" + __doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
