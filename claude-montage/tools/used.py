#!/usr/bin/env python3
"""used.py — реестр того, что уже стояло в роликах: рефы Тома и футажи (видео, фото, стоки).

Правило системы: в новый ролик не ставим реф или футаж, который уже был в другом ролике.
Реестр общий для всех роликов и клиентов, хранится у человека на компьютере:
  ~/.claude/tom-noske/использовано.tsv   (другой путь: переменная TOM_USED)

Команды:
  used.py check <реф|файл>...                 свободно или уже было (где и когда); код выхода 1, если было
  used.py add "<ролик>" <реф|файл>...         записать, что это стоит в ролике
  used.py from-ae "<Комп>" ["<ролик>"] [--add] все футажи композиции (с вложенными): проверить, с --add записать
  used.py list [N]                            последние N записей (по умолчанию 40)

Реф пишется как в индексе анимаций: 02/n065, 04/79 (можно имя файла «02/n065_circle.mp4» — номер возьмётся сам).
Футаж узнаётся по имени файла + размеру, поэтому тот же сток под другим путём тоже поймается.
Звуки (только аудио) не учитываются: одинаковые SFX у клиента — это нормально.
"""
import csv, datetime, json, os, re, sys

DB = os.path.expanduser(os.environ.get("TOM_USED", "~/.claude/tom-noske/использовано.tsv"))
REF = re.compile(r"^(?:.*/)?(0[1-5])/(n?\d+)", re.I)


def key_of(arg):
    m = REF.match(arg.strip())
    if m and not os.path.exists(arg):
        return "реф", "%s/%s" % (m.group(1), m.group(2).lower()), arg
    p = os.path.expanduser(arg)
    name = os.path.basename(p).lower()
    size = os.path.getsize(p) if os.path.isfile(p) else ""
    return "футаж", "%s|%s" % (name, size) if size != "" else name, os.path.basename(p)


def load():
    if not os.path.exists(DB):
        return []
    with open(DB, encoding="utf-8") as f:
        return [r for r in csv.reader(f, delimiter="\t") if len(r) >= 5]


def find(rows, kind, key):
    name = key.split("|")[0]
    for r in reversed(rows):
        if r[2] != kind:
            continue
        if r[3] == key or (kind == "футаж" and (r[3].split("|")[0] == name and ("|" not in r[3] or "|" not in key))):
            return r
    return None


def check(args, rows):
    busy = 0
    for a in args:
        kind, key, label = key_of(a)
        r = find(rows, kind, key)
        if r:
            busy += 1
            print("ЗАНЯТО  %s %s — уже был в «%s» (%s)" % (kind, label, r[1], r[0]))
        else:
            print("свободно %s %s" % (kind, label))
    return busy


def add(reel, args, rows):
    os.makedirs(os.path.dirname(DB), exist_ok=True)
    today = datetime.date.today().isoformat()
    with open(DB, "a", encoding="utf-8", newline="") as f:
        w = csv.writer(f, delimiter="\t")
        for a in args:
            kind, key, label = key_of(a)
            r = find(rows, kind, key)
            if r and r[1] == reel:
                continue
            w.writerow([today, reel, kind, key, label])
            print("записал %s %s → «%s»" % (kind, label, reel))


FOOTAGE_JSX = r"""
var seen={}, out=[];
function walk(c){ for (var i=1;i<=c.numLayers;i++){ var s=c.layer(i).source; if(!s) continue;
  if (s instanceof CompItem){ if(!seen["c"+s.id]){ seen["c"+s.id]=1; walk(s);} continue; }
  if (s instanceof FootageItem && s.mainSource && s.mainSource.file && s.hasVideo){
    var p=s.mainSource.file.fsName; if(!seen[p]){ seen[p]=1; out.push(p);} } } }
var C=null; for (var i=1;i<=app.project.numItems;i++){ var it=app.project.item(i);
  if (it instanceof CompItem && (it.name===$.global.COMP || String(it.id)===$.global.COMP)) C=it; }
if(!C) throw new Error("нет композиции "+$.global.COMP);
walk(C); out;
"""


def from_ae(comp):
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import ae  # noqa
    f = os.path.join(ae.TMP, "used_footage.jsx")
    open(f, "w", encoding="utf-8").write(FOOTAGE_JSX)
    try:
        return ae.need(ae.run_file(f, globals_={"COMP": comp})) or []
    finally:
        os.remove(f)


def main(a):
    if not a or a[0] in ("-h", "--help", "help"):
        print(__doc__)
        return 0
    rows, cmd = load(), a[0]
    if cmd == "check":
        return 1 if check(a[1:], rows) else 0
    if cmd == "add" and len(a) >= 3:
        add(a[1], a[2:], rows)
        return 0
    if cmd == "from-ae" and len(a) >= 2:
        files = from_ae(a[1])
        reel = a[2] if len(a) > 2 and a[2] != "--add" else a[1]
        others = [r for r in rows if r[1] != reel]
        print("футажей в «%s»: %d" % (a[1], len(files)))
        busy = check(files, others)
        if "--add" in a:
            add(reel, files, rows)
        return 1 if busy else 0
    if cmd == "list":
        n = int(a[1]) if len(a) > 1 else 40
        for r in rows[-n:]:
            print("%s  %-24s %-6s %s" % (r[0], r[1], r[2], r[4]))
        print("всего записей: %d  (%s)" % (len(rows), DB))
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
