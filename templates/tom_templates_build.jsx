// Tom Noske minimal — шаблоны карточек по замерам 190 карточек Тома.
// Запуск: After Effects → File → Scripts → Run Script File… → этот файл.
// Создаёт папку «TOM TEMPLATES» с готовыми композициями 1080×1920.
// Ничего существующего не меняет.
(function () {
    var W = 1080, H = 1920, FPS = 30;
    var C = {
        graphite: [0x10, 0x1A, 0x1A], cream: [0xEE, 0xEA, 0xE2], green: [0x1E, 0x41, 0x3C], white: [0xF3, 0xF5, 0xFB],
        tCream: [0xE0, 0xC6, 0xB5], tOff: [0xF1, 0xF0, 0xEC], tInk: [0x1A, 0x38, 0x37], tSoft: [0xA9, 0xB0, 0xA8]
    };
    var SANS = "HelveticaNeue-Bold", SERIF = "PlayfairDisplayItalic-BlackItalic";
    function rgb(a) { return [a[0] / 255, a[1] / 255, a[2] / 255]; }
    var proj = app.project;
    var folder = proj.items.addFolder("TOM TEMPLATES");
    function comp(name, dur) { var c = proj.items.addComp(name, W, H, 1, dur || 3, FPS); c.parentFolder = folder; return c; }
    function bg(c, col, name, inP, outP) {
        var s = c.layers.addSolid(rgb(col), name || "фон", W, H, 1); s.moveToEnd();
        if (inP !== undefined) { s.inPoint = inP; s.outPoint = outP; }
        return s;
    }
    function txt(c, s, font, size, col, track, y, inP, outP) {
        var L = c.layers.addText(s);
        var p = L.property("Source Text"); var d = p.value;
        d.resetCharStyle(); d.font = font; d.fontSize = size; d.fillColor = rgb(col); d.applyFill = true;
        d.tracking = track; d.justification = ParagraphJustification.CENTER_JUSTIFY; d.leading = Math.round(size * 1.0);
        p.setValue(d);
        var r = L.sourceRectAtTime(0, false);
        L.property("Transform").property("Anchor Point").setValue([r.left + r.width / 2, r.top + r.height / 2]);
        L.property("Transform").property("Position").setValue([W / 2, y || H / 2]);
        if (inP !== undefined) { L.inPoint = inP; L.outPoint = outP; }
        return L;
    }
    // Reels Pro 3.0 (Saeed Reels) — по слову снизу, только на ключевых словах
    function reelsIn(L, t) {
        var an = L.property("Text").property("Animators").addProperty("ADBE Text Animator"); an.name = "SaeedReels_In";
        var sel = an.property("Selectors").addProperty("ADBE Text Selector");
        var adv = sel.property("Advanced");
        adv.property("Based On").setValue(3); adv.property("Shape").setValue(2);
        adv.property("Ease High").setValue(-50); adv.property("Ease Low").setValue(100);
        sel.property("Offset").expression = "var m=thisLayer.marker; var T=m.numKeys?m.key(1).time:inPoint+0.35; linear(time,inPoint,T,-100,100)";
        var pr = an.property("Properties");
        pr.addProperty("ADBE Text Position 3D").setValue([0, 100, 0]);
        pr.addProperty("ADBE Text Opacity").setValue(0);
        pr.addProperty("ADBE Text Blur").setValue([15, 15]);
        L.property("Marker").setValueAtTime(t, new MarkerValue("In"));
    }
    function rect(c, w, h, r, col, name, y) {
        var L = c.layers.addShape(); L.name = name;
        var g = L.property("Contents").addProperty("ADBE Vector Group");
        var rr = g.property("Contents").addProperty("ADBE Vector Shape - Rect");
        rr.property("Size").setValue([w, h]); rr.property("Roundness").setValue(r);
        g.property("Contents").addProperty("ADBE Vector Graphic - Fill").property("Color").setValue(rgb(col));
        L.property("Transform").property("Position").setValue([W / 2, y]);
        var sh = L.property("Effects").addProperty("ADBE Drop Shadow");
        sh.property("Opacity").setValue(45); sh.property("Distance").setValue(18); sh.property("Softness").setValue(60); sh.property("Direction").setValue(180);
        return L;
    }

    // 01 Пачка слов: фраза по слову, фон чередуется, жёсткие склейки
    var words = ["это", "не", "про", "монтаж"], seq = [C.graphite, C.cream, C.green, C.graphite], tc = [C.tCream, C.tInk, C.tOff, C.tCream];
    var c1 = comp("T01 Пачка слов (фраза по слову)", 0.4 * words.length + 0.6);
    for (var i = 0; i < words.length; i++) {
        var a = 0.4 * i, b = (i == words.length - 1) ? c1.duration : a + 0.4;
        var big = (i == words.length - 1);
        txt(c1, words[i], SANS, big ? 170 : 92, tc[i], big ? -50 : -30, H / 2, a, b).name = "слово " + (i + 1);
        bg(c1, seq[i], "фон " + (i + 1), a, b);
    }

    // 02–04 Одно слово на трёх фонах
    var pairs = [["T02 Слово · графит", C.graphite, C.tCream], ["T03 Слово · зелёный", C.green, C.tOff], ["T04 Слово · крем", C.cream, C.tInk]];
    for (var p = 0; p < pairs.length; p++) { var cc = comp(pairs[p][0]); bg(cc, pairs[p][1]); txt(cc, "слово", SANS, 92, pairs[p][2], -30); }

    // 05 Акцент крупно (точка на конце — у Тома так на ударных)
    var c5 = comp("T05 Акцент крупно"); bg(c5, C.graphite); reelsIn(txt(c5, "просто.", SANS, 190, C.tCream, -50), 0.35);

    // 06 Акцент засечками — ОДНО короткое слово (до 7 букв)
    var c6 = comp("T06 Акцент засечками (1 слово до 7 букв)"); bg(c6, C.cream); reelsIn(txt(c6, "легко", SERIF, 180, C.tInk, -10), 0.35);

    // 07 Локап: мелкое + крупное засечками + мелкое, строки почти касаются
    var c7 = comp("T07 Локап мелкое-КРУПНОЕ-мелкое"); bg(c7, C.cream);
    // мелкие строки ставятся от реальных краёв крупного слова, зазор 18 px
    var Lb = txt(c7, "карьера", SERIF, 170, C.tInk, -10, H / 2);
    var hb = Lb.sourceRectAtTime(0, false).height;
    var t1 = txt(c7, "это", SANS, 44, C.tInk, 0, 0); t1.property("Transform").property("Position").setValue([W / 2, H / 2 - hb / 2 - 18 - t1.sourceRectAtTime(0, false).height / 2]);
    var t2 = txt(c7, "которую он строит", SANS, 44, C.tInk, 0, 0); t2.property("Transform").property("Position").setValue([W / 2, H / 2 + hb / 2 + 18 + t2.sourceRectAtTime(0, false).height / 2]);
    reelsIn(Lb, 0.35);

    // 08 Метка в скобках + стопка
    var c8 = comp("T08 Метка [В СКОБКАХ] + стопка"); bg(c8, C.graphite);
    txt(c8, "[ОФФЕР]", SANS, 46, C.tCream, 0, H / 2 - 110); txt(c8, "понятный", SANS, 64, C.tCream, -20, H / 2); txt(c8, "с дедлайном", SANS, 64, C.tCream, -20, H / 2 + 80);

    // 09 Фото/видео-вставка: карточка на креме, слово над ней
    var c9 = comp("T09 Фото-вставка на креме"); bg(c9, C.cream);
    rect(c9, 760, 430, 28, [0x30, 0x30, 0x30], "сюда видео (матт или замена)", H / 2 + 40);
    txt(c9, "слово", SANS, 72, C.tInk, -20, H / 2 - 260);

    // 10 UI-карточка: белая карточка, мягкая тень, цифра
    var c10 = comp("T10 UI-карточка с цифрой"); bg(c10, C.cream);
    rect(c10, 820, 300, 36, [0xFF, 0xFF, 0xFF], "карточка", H / 2);
    txt(c10, "ДОХОД ЗА МЕСЯЦ", SANS, 30, C.tSoft, 40, H / 2 - 70); var n = txt(c10, "$10 000", SANS, 120, C.tInk, -30, H / 2 + 30); reelsIn(n, 0.35);

    // 11 Субтитр поверх головы (одно место на весь ролик)
    var c11 = comp("T11 Субтитр поверх видео", 3);
    var s = txt(c11, "одно место", SANS, 92, C.tCream, -30, 1150);
    var ds = s.property("Effects").addProperty("ADBE Drop Shadow"); ds.property("Distance").setValue(0); ds.property("Softness").setValue(40); ds.property("Opacity").setValue(150);
    $.writeln("TOM TEMPLATES: 11 шаблонов готово");
})();
