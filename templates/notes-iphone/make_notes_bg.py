"""Фон для шаблона «Заметки iPhone» (реф Тома 04/n027).

Рисует 1080x1920: бежевый фон с виньеткой, белый телефон со смещением вправо,
шапку «‹ Заметки», панель инструментов и размытую русскую клавиатуру.
Текста списка на картинке нет: его печатает AE (notes_iphone_template.aep).

Запуск:  python3 make_notes_bg.py [путь_к_png]
По умолчанию пишет notes_iphone_bg.png рядом со скриптом. Нужен Pillow и macOS
(шрифт /System/Library/Fonts/HelveticaNeue.ttc).
"""
import os, sys
from PIL import Image, ImageDraw, ImageFilter, ImageFont

OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), 'notes_iphone_bg.png')

W, H = 1080, 1920
bg = Image.new('RGB', (W, H), (236, 230, 218))
v = Image.new('L', (W, H), 0); ImageDraw.Draw(v).ellipse((-300, -200, W + 300, H + 300), fill=255)
v = v.filter(ImageFilter.GaussianBlur(260))
bg = Image.composite(bg, Image.new('RGB', (W, H), (214, 206, 192)), v)
px0, py0, px1, py1 = 250, 190, 1200, 2050
shadow = Image.new('L', (W, H), 0); ImageDraw.Draw(shadow).rounded_rectangle((px0 - 10, py0 + 30, px1, py1), 95, fill=120)
bg.paste((170, 160, 145), (0, 0), shadow.filter(ImageFilter.GaussianBlur(45)))
phone = Image.new('RGB', (W, H), (255, 255, 255))
m = Image.new('L', (W, H), 0); ImageDraw.Draw(m).rounded_rectangle((px0, py0, px1, py1), 95, fill=255)
bg.paste(phone, (0, 0), m)
d = ImageDraw.Draw(bg)
HN = '/System/Library/Fonts/HelveticaNeue.ttc'
def f(s, i=0): return ImageFont.truetype(HN, s, index=i)
Y = (227, 166, 42)
d.text((px0 + 48, py0 + 70), '‹ Заметки', font=f(38), fill=Y, anchor='lm')
for k, x in enumerate([px0 + 600, px0 + 690, px0 + 780, px0 + 870]):
    d.ellipse((x - 22, py0 + 48, x + 22, py0 + 92), outline=Y, width=4)
# панель инструментов над клавиатурой
ty = 1395
d.text((px0 + 70, ty), 'Aa', font=f(40), fill=(60, 60, 60), anchor='mm')
for k, x in enumerate([px0 + 230, px0 + 380, px0 + 530, px0 + 680, px0 + 830]):
    d.rounded_rectangle((x - 22, ty - 18, x + 22, ty + 18), 8, outline=(70, 70, 70), width=4)
# клавиатура
kb = Image.new('RGB', (W, H), (0, 0, 0)); kd = ImageDraw.Draw(kb)
ky0 = 1460
kd.rectangle((0, ky0, W, H), fill=(210, 213, 219))
# строка подсказок (разделители; само слово-подсказку пишет AE)
kd.line([(px0 + 315, ky0 + 22), (px0 + 315, ky0 + 82)], fill=(185, 188, 195), width=3)
kd.line([(px0 + 625, ky0 + 22), (px0 + 625, ky0 + 82)], fill=(185, 188, 195), width=3)
rows = ['йцукенгшщзх', 'фывапролджэ', 'ячсмитьбю']
kw = 96
for r, row in enumerate(rows):
    x = px0 + 18 + (0 if r < 2 else kw * 1.4)
    yy = ky0 + 120 + r * 150
    for ch in row:
        kd.rounded_rectangle((x + 6, yy, x + kw - 6, yy + 122), 14, fill=(255, 255, 255))
        kd.text((x + kw / 2, yy + 60), ch, font=f(52), fill=(25, 25, 25), anchor='mm')
        x += kw
km = Image.new('L', (W, H), 0); ImageDraw.Draw(km).rectangle((0, ky0, W, H), fill=255)
km = Image.composite(km, Image.new('L', (W, H), 0), m)
bg.paste(kb.filter(ImageFilter.GaussianBlur(5.5)), (0, 0), km)
bg.save(OUT)
print('ok', OUT)
