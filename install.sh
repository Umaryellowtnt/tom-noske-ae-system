#!/bin/bash
# Установка системы Tom Noske минимализм для Claude Code.
# Запуск: bash install.sh            (флаг --whisper дополнительно ставит faster-whisper для words.py)
set -u
REPO="$(cd "$(dirname "$0")" && pwd)"
SK="$HOME/.claude/skills"
BK="$HOME/.claude/skills-backup/$(date +%Y%m%d-%H%M%S)"
ok()   { printf '  \033[32m✓\033[0m %s\n' "$1"; }
warn() { printf '  \033[33m!\033[0m %s\n' "$1"; }

echo "Tom Noske минимализм → $REPO"

echo "1. Скиллы в $SK"
mkdir -p "$SK"
for d in "$REPO"/skills/*/; do
  name="$(basename "$d")"
  if [ -e "$SK/$name" ]; then
    mkdir -p "$BK" && mv "$SK/$name" "$BK/$name" && warn "старый $name сохранён в $BK/$name"
  fi
  cp -R "$d" "$SK/$name"
  python3 - "$SK/$name" "$REPO" <<'PY'
import os, sys
root, repo = sys.argv[1], sys.argv[2]
for dp, _, fs in os.walk(root):
    for f in fs:
        if f.endswith(".md"):
            p = os.path.join(dp, f); s = open(p, encoding="utf-8").read()
            if "__REPO__" in s:
                open(p, "w", encoding="utf-8").write(s.replace("__REPO__", repo))
PY
  ok "$name"
done

echo "2. Python-пакеты"
if command -v python3 >/dev/null; then
  PKGS="pillow av"
  [ "${1:-}" = "--whisper" ] && PKGS="$PKGS faster-whisper"
  if python3 -m pip install --user --quiet $PKGS 2>/dev/null; then ok "$PKGS"; else warn "не удалось: python3 -m pip install --user $PKGS"; fi
else
  warn "нет python3: поставь Xcode Command Line Tools (xcode-select --install)"
fi

echo "3. Проверка"
AE="$(ls -d /Applications/Adobe\ After\ Effects* 2>/dev/null | tail -1)"
[ -n "$AE" ] && ok "$(basename "$AE")" || warn "After Effects не найден в /Applications"
command -v ffmpeg >/dev/null && ok "ffmpeg" || warn "нет ffmpeg (нужен только для нарезки рефов): brew install ffmpeg"
ls "$HOME/Library/Fonts"/Playfair* /Library/Fonts/Playfair* >/dev/null 2>&1 && ok "Playfair Display" \
  || warn "нет Playfair Display: скачай с fonts.google.com, поставь только Black Italic и Bold Italic"
[ "$(uname)" = "Darwin" ] || warn "не Mac: ae.py (osascript) не работает, JSX запускай через File → Scripts"

echo
echo "Готово. В After Effects включи: Settings → Scripting & Expressions → Allow Scripts to Write Files and Access Network."
echo "Потом напиши Claude: «Смонтируй в стиле Тома по системе. Композиция: <имя>. Сначала драфт»."
