// montage.jsx — библиотека сборки рилса в AE кодом (claude-montage).
// Замеры сняты с проектов «дамирэирастана_1» и «ИВЗ фрамбиня» (выгрузка .claude.json):
//   Flashbang  : Exposure 0 → 1.365 за 2 кадра (25fps) → 0 за 6 кадров, adjustment-слой
//   Shake      : Gaussian Blur 0 → 16.5 за 3 кадра → 0 за 8; + S_DissolveShake (Sapphire) если есть
//   Телефон in : Position Y +1566 px → место за 0.76 с, изинг 90/90
//   Телефон out: вверх за 1.32–1.52 с, изинг 90/90
//   Reels-скролл: шаг 1473 px за 0.32 с, изинг 76/76
//   Дрожание   : 2× Turbulent Displace (Amount 3 / Size 50 / Cx 2 и Amount 30 / Size 5 / Cx 5),
//                Evolution = posterizeTime(8); time*1500 % 32400
//   Субтитры   : Rubik Regular 63, трекинг −54, по центру, белые (или чёрные на светлом)
//   Pop-in     : 0 → 100% с одним отскоком (как AC IN [NWX], Number of bounces 1)
// Файл ASCII-safe только в коде; строки с кириллицей — в данных E из Python.

var M = {};
M.LOG = [];
M.log = function (s) { M.LOG.push(String(s)); };

// ---------- поиск / создание ----------
M.findComp = function (name) {
    for (var i = 1; i <= app.project.numItems; i++) {
        var it = app.project.item(i);
        if (it instanceof CompItem && (it.name === name || String(it.id) === String(name))) return it;
    }
    return null;
};
M.comp = function (name, w, h, fps, dur) {
    var c = M.findComp(name);
    if (c) return c;
    return app.project.items.addComp(name, w || 1080, h || 1920, 1, dur || 30, fps || 25);
};
M.folder = function (name) {
    for (var i = 1; i <= app.project.numItems; i++) {
        var it = app.project.item(i);
        if (it instanceof FolderItem && it.name === name) return it;
    }
    return app.project.items.addFolder(name);
};

// импорт без дублей; имена с «й/ё» (NFD) и неразрывными пробелами ищутся по папке
M._norm = function (s) {
    return String(s).replace(/\u0438\u0306/g, "\u0439").replace(/\u0418\u0306/g, "\u0419")
        .replace(/\u0435\u0308/g, "\u0451").replace(/\u0415\u0308/g, "\u0401")
        .replace(/\u00a0/g, " ").replace(/\s+/g, " ");
};
M.resolve = function (path) {
    var f = new File(path);
    if (f.exists) return f;
    var parts = path.split("/"), cur = new Folder("/");
    for (var i = 1; i < parts.length; i++) {
        if (!parts[i]) continue;
        var want = parts[i], hit = null;
        var kids = cur.getFiles();
        for (var k = 0; k < kids.length; k++) {
            var nm = decodeURI(kids[k].name);
            if (nm === want || M._norm(nm) === M._norm(want)) { hit = kids[k]; break; }
        }
        if (!hit) return null;
        cur = hit;
    }
    return cur instanceof File ? cur : new File(cur.fsName);
};
M.importFile = function (path, folderName) {
    if (typeof path === "number") return app.project.itemByID(path);
    var f = M.resolve(path);
    if (!f || !f.exists) { M.log("NO FILE " + path); return null; }
    for (var i = 1; i <= app.project.numItems; i++) {
        var it = app.project.item(i);
        if (it instanceof FootageItem && it.file && it.file.fsName === f.fsName) return it;
    }
    var item = app.project.importFile(new ImportOptions(f));
    if (folderName) item.parentFolder = M.folder(folderName);
    return item;
};

// ---------- время / ключи ----------
M.q = function (comp, t) { var fd = comp.frameDuration; return Math.round(t / fd) * fd; };
// keys: [[t, v], ...]; ease: число (influence %, 0 скорость) | "linear" | "hold" | [inInf, outInf]
M.key = function (prop, keys, ease) {
    for (var i = 0; i < keys.length; i++) prop.setValueAtTime(keys[i][0], keys[i][1]);
    var dims = 1;
    try { var v = prop.keyValue(1); if (v instanceof Array) dims = prop.propertyValueType === PropertyValueType.TwoD_SPATIAL || prop.propertyValueType === PropertyValueType.ThreeD_SPATIAL ? 1 : v.length; } catch (e) {}
    for (var k = 1; k <= prop.numKeys; k++) {
        if (ease === "linear") { prop.setInterpolationTypeAtKey(k, KeyframeInterpolationType.LINEAR); continue; }
        if (ease === "hold") { prop.setInterpolationTypeAtKey(k, KeyframeInterpolationType.HOLD); continue; }
        var infIn = ease instanceof Array ? ease[0] : (ease || 75), infOut = ease instanceof Array ? ease[1] : (ease || 75);
        var ei = [], eo = [];
        for (var d = 0; d < dims; d++) { ei.push(new KeyframeEase(0, infIn)); eo.push(new KeyframeEase(0, infOut)); }
        try { prop.setTemporalEaseAtKey(k, ei, eo); } catch (e2) {}
    }
    return prop;
};
M.tr = function (layer, name) { return layer.property("ADBE Transform Group").property(name); };
// Эффекты: после setValue AE инвалидирует ссылки на эффект — всегда берём заново по индексу.
M.fx = function (layer, matchName, name) {
    var e = layer.property("ADBE Effect Parade").addProperty(matchName);
    if (name) e.name = name;
    return layer.property("ADBE Effect Parade").numProperties;
};
M.fxp = function (layer, idx, prop) { return layer.property("ADBE Effect Parade").property(idx).property(prop); };

// ---------- слои ----------
M.name = function (layer, n) { layer.name = (M.PREFIX || "") + n; return layer; };
M.cleanup = function (comp, prefix) {
    for (var i = comp.numLayers; i >= 1; i--) if (comp.layer(i).name.indexOf(prefix) === 0) comp.layer(i).remove();
};
M.span = function (layer, t0, t1) {
    layer.startTime = 0; // footage: startTime задаём отдельно через M.footage
    layer.inPoint = t0; layer.outPoint = t1;
    return layer;
};
// видео/фото на весь кадр (cover) или вписать (contain)
M.footage = function (comp, path, t0, t1, o) {
    o = o || {};
    var it = M.importFile(path, o.folder || "_footage");
    if (!it) return null;
    var l = comp.layers.add(it);
    l.startTime = t0 - (o.srcIn || 0);
    l.inPoint = t0; l.outPoint = t1;
    var sw = it.width, sh = it.height, s;
    if (o.fit === "contain") s = Math.min(comp.width / sw, comp.height / sh);
    else if (typeof o.fit === "number") s = o.fit / 100;
    else s = Math.max(comp.width / sw, comp.height / sh);
    M.tr(l, "ADBE Scale").setValue([s * 100 * (o.zoom || 1), s * 100 * (o.zoom || 1)]);
    M.tr(l, "ADBE Position").setValue([comp.width / 2 + (o.x || 0), comp.height / 2 + (o.y || 0)]);
    if (o.mute && l.hasAudio) l.audioEnabled = false;
    if (o.name) M.name(l, o.name);
    return l;
};
M.audio = function (comp, path, t, db, o) {
    o = o || {};
    var it = M.importFile(path, "_audio");
    if (!it) return null;
    var l = comp.layers.add(it);
    l.startTime = t - (o.srcIn || 0);
    if (o.len) l.outPoint = t + o.len;
    if (db) l.property("ADBE Audio Group").property("ADBE Audio Levels").setValue([db, db]);
    M.name(l, o.name || ("sfx " + it.name));
    return l;
};
M.adjust = function (comp, t0, t1, name) {
    var l = comp.layers.addSolid([1, 1, 1], (M.PREFIX || "") + name, comp.width, comp.height, 1, t1 - t0);
    l.adjustmentLayer = true; l.inPoint = t0; l.outPoint = t1;
    return l;
};

// ---------- текст ----------
M.TEXT = { font: "Rubik-Regular", size: 63, tracking: -54, color: [1, 1, 1], y: null, leading: null };
M.text = function (comp, str, t0, t1, o) {
    o = o || {};
    var l = comp.layers.addText(str);
    var p = l.property("ADBE Text Properties").property("ADBE Text Document");
    var td = p.value;
    try { td.resetCharStyle(); td.resetParagraphStyle(); } catch (e0) {}
    td.font = o.font || M.TEXT.font;
    td.fontSize = o.size || M.TEXT.size;
    td.tracking = o.tracking !== undefined ? o.tracking : M.TEXT.tracking;
    td.applyFill = true; td.fillColor = o.color || M.TEXT.color;
    td.applyStroke = !!o.stroke;
    if (o.stroke) { td.strokeColor = o.strokeColor || [0, 0, 0]; td.strokeWidth = o.stroke; td.strokeOverFill = false; }
    td.justification = o.align === "left" ? ParagraphJustification.LEFT_JUSTIFY : ParagraphJustification.CENTER_JUSTIFY;
    if (o.leading || M.TEXT.leading) { td.autoLeading = false; td.leading = o.leading || M.TEXT.leading; }
    p.setValue(td);
    l.inPoint = t0; l.outPoint = t1;
    // якорь в центр текста → позиция = центр строки
    var r = l.sourceRectAtTime(t0, false);
    M.tr(l, "ADBE Anchor Point").setValue([r.left + r.width / 2, r.top + r.height / 2]);
    var y = o.y !== undefined ? o.y : (M.TEXT.y !== null ? M.TEXT.y : comp.height / 2);
    M.tr(l, "ADBE Position").setValue([o.x !== undefined ? o.x : comp.width / 2, y]);
    if (o.shadow) {
        var di = M.fx(l, "ADBE Drop Shadow");
        M.fxp(l, di, "ADBE Drop Shadow-0002").setValue(o.shadow.opacity || 120);
        M.fxp(l, di, "ADBE Drop Shadow-0004").setValue(o.shadow.distance || 0);
        M.fxp(l, di, "ADBE Drop Shadow-0005").setValue(o.shadow.softness || 40);
    }
    M.name(l, o.name || ("txt " + str.substring(0, 20)));
    return l;
};

// Субтитры по центру: words_cut.json → фразы по maxWords/maxChars, без повторов и наложений.
// o.mode: "chunk" (фраза целиком), "build" (слова дописываются в фразе), "word" (по одному слову)
M.subtitles = function (comp, words, o) {
    o = o || {};
    var maxW = o.maxWords || 3, maxC = o.maxChars || 18, gapBreak = o.gap || 0.35, lead = o.lead || 0;
    var chunks = [], cur = [];
    for (var i = 0; i < words.length; i++) {
        var w = words[i], txt = String(w[2]);
        var prev = cur.length ? cur[cur.length - 1] : null;
        var len = 0; for (var j = 0; j < cur.length; j++) len += String(cur[j][2]).length + 1;
        if (cur.length && (cur.length >= maxW || len + txt.length > maxC || w[0] - prev[1] > gapBreak || /[.!?,:]$/.test(String(prev[2])))) {
            chunks.push(cur); cur = [];
        }
        cur.push(w);
    }
    if (cur.length) chunks.push(cur);
    var layers = [];
    for (var c = 0; c < chunks.length; c++) {
        var ch = chunks[c];
        var t0 = M.q(comp, ch[0][0] - lead);
        var t1 = c + 1 < chunks.length ? M.q(comp, Math.min(chunks[c + 1][0][0] - lead, ch[ch.length - 1][1] + (o.hold || 0.6))) : M.q(comp, ch[ch.length - 1][1] + (o.hold || 0.6));
        if (o.until && t1 > o.until) t1 = o.until;
        if (o.skip && o.skip(t0, t1)) continue;
        var strs = []; for (var s = 0; s < ch.length; s++) strs.push(String(ch[s][2]).replace(/[.,!?:;]+$/, o.keepPunct ? "$&" : ""));
        if (o.lower) for (var s2 = 0; s2 < strs.length; s2++) strs[s2] = strs[s2].toLowerCase();
        if (o.mode === "word") {
            for (var k = 0; k < ch.length; k++) {
                var a = M.q(comp, ch[k][0] - lead), b = k + 1 < ch.length ? M.q(comp, ch[k + 1][0] - lead) : t1;
                if (b <= a) b = a + comp.frameDuration;
                var lw = M.text(comp, strs[k], a, b, o.text || {});
                if (o.pop !== false) M.popIn(lw, a, o.popOpts);
                layers.push(lw);
            }
        } else {
            var lc = M.text(comp, strs.join(" "), t0, t1 > t0 ? t1 : t0 + comp.frameDuration, o.text || {});
            if (o.pop !== false) M.popIn(lc, t0, o.popOpts);
            layers.push(lc);
        }
    }
    return layers;
};

// ---------- анимации (замеры) ----------
// pop-in с одним отскоком: 0 → over → 100. o.dur общая длительность, o.over перелёт в %
M.popIn = function (layer, t, o) {
    o = o || {};
    var comp = layer.containingComp, s = M.tr(layer, "ADBE Scale"), base = s.value;
    var d = o.dur || 0.28, over = o.over || 112;
    var t0 = M.q(comp, t), t1 = M.q(comp, t + d * 0.55), t2 = M.q(comp, t + d);
    var bx = base[0] / 100, by = base[1] / 100;
    M.key(s, [[t0, [0, 0]], [t1, [over * bx, over * by]], [t2, [base[0], base[1]]]], [60, 60]);
    if (o.fade !== false) M.key(M.tr(layer, "ADBE Opacity"), [[t0, 0], [M.q(comp, t + 0.08), 100]], "linear");
    return layer;
};
M.popOut = function (layer, t, o) {
    o = o || {};
    var comp = layer.containingComp, s = M.tr(layer, "ADBE Scale"), base = s.valueAtTime(t, false);
    var d = o.dur || 0.2;
    M.key(s, [[M.q(comp, t - d), base], [M.q(comp, t), [0, 0]]], [70, 70]);
    return layer;
};
// Flashbang: вспышка на склейке
M.flash = function (comp, t, o) {
    o = o || {};
    var fd = comp.frameDuration, t0 = M.q(comp, t);
    var a = M.adjust(comp, t0, t0 + fd * 9, "UI | Flashbang");
    var i = M.fx(a, "ADBE Exposure2");
    M.key(M.fxp(a, i, "ADBE Exposure2-0003"), [[t0, 0], [t0 + fd * 2, o.peak || 1.365], [t0 + fd * 8, 0]], "linear");
    return a;
};
// Shake на переходе: размытие + тряска (Sapphire S_DissolveShake если установлен, иначе Transform+wiggle)
M.shake = function (comp, t, o) {
    o = o || {};
    var fd = comp.frameDuration, t0 = M.q(comp, t);
    var a = M.adjust(comp, t0, t0 + fd * 12, "UI Library | Shake");
    var g = M.fx(a, "ADBE Gaussian Blur 2");
    M.fxp(a, g, "ADBE Gaussian Blur 2-0003").setValue(1); // Repeat Edge Pixels
    M.key(M.fxp(a, g, "ADBE Gaussian Blur 2-0001"), [[t0, 0], [t0 + fd * 3, o.blur || 16.5], [t0 + fd * 11, 0]], "linear");
    var si = 0;
    if (o.sapphire !== false) { try { si = M.fx(a, "S_DissolveShake"); } catch (e) { si = 0; } }
    if (si) {
        try {
            M.key(M.fxp(a, si, "Dissolve Percent"), [[t0, 0], [t0 + fd * 3, 4], [t0 + fd * 10, 0]], "linear");
            M.fxp(a, si, "Z Rand Amp").setValue(660.96);
            M.fxp(a, si, "Tilt Rand Amp").setValue(3.9);
        } catch (e3) { M.log("sapphire: " + e3.toString()); }
    } else {
        var ti = M.fx(a, "ADBE Geometry2");
        M.fxp(a, ti, "ADBE Geometry2-0002").expression = "var a=linear(time," + t0 + "," + (t0 + fd * 11) + ",40,0); var w=wiggle(25,a); [w[0],w[1]]";
        M.fxp(a, ti, "ADBE Geometry2-0007").expression = "linear(time," + t0 + "," + (t0 + fd * 11) + ",2.5,0)*Math.sin(time*90)";
    }
    return a;
};
// Дрожание («твой пресет»): 2× Turbulent Displace + слайдеры, как в iphone_kontur.png
M.jitter = function (layer, o) {
    o = o || {};
    function slider(n, v) { var i = M.fx(layer, "ADBE Slider Control", n); M.fxp(layer, i, 1).setValue(v); }
    slider("Overall Displacement", o.overall || 3);
    slider("Rough Edges", o.rough || 30);
    slider("Effect Speed", o.speed || 8);
    slider("Wiggle Amount", o.wiggle || 1500);
    var evo = 'posterizeTime(effect("Effect Speed")(1));\ntime*effect("Wiggle Amount")(1)%32400;';
    var set = [["Turbulent Displace - Low Freq", 'effect("Overall Displacement")(1)', 50, 2],
               ["Turbulent Displace - High Freq", 'effect("Rough Edges")(1)', 5, 5]];
    for (var k = 0; k < set.length; k++) {
        var i = M.fx(layer, "ADBE Turbulent Displace", set[k][0]);
        M.fxp(layer, i, "ADBE Turbulent Displace-0003").setValue(set[k][2]);
        M.fxp(layer, i, "ADBE Turbulent Displace-0005").setValue(set[k][3]);
        M.fxp(layer, i, "ADBE Turbulent Displace-0012").setValue(3); // Pinning: Pin All
        M.fxp(layer, i, "ADBE Turbulent Displace-0002").expression = set[k][1];
        M.fxp(layer, i, "ADBE Turbulent Displace-0006").expression = evo;
    }
    return layer;
};
// зерно на весь ролик: Noise HLS Auto, тип Grain. amount — % шума (гайд: «шум 3%»), speed — скорость (12)
M.grain = function (comp, o) {
    o = o || {};
    var a = M.adjust(comp, 0, comp.duration, "Grain");
    var i = M.fx(a, "ADBE Noise HLS Auto");
    M.fxp(a, i, "ADBE Noise HLS Auto-0001").setValue(3);                                   // Noise: Grain
    M.fxp(a, i, "ADBE Noise HLS Auto-0003").setValue(Math.min(10, (o.amount || 3) / 10));   // Lightness (в скрипте 0–10 = 0–100%)
    M.fxp(a, i, "ADBE Noise HLS Auto-0005").setValue(o.size || 1);                          // Grain Size
    M.fxp(a, i, "ADBE Noise HLS Auto-0006").setValue(o.speed || 12);                        // Noise Animation Speed
    return a;
};
// телефон въезжает снизу (0.76 с, изинг 90), уезжает вверх (1.32 с, изинг 90)
M.phoneIn = function (layer, t, o) {
    o = o || {};
    var comp = layer.containingComp, p = M.tr(layer, "ADBE Position"), end = o.to || p.value;
    M.key(p, [[M.q(comp, t), [end[0], end[1] + (o.dist || 1566)]], [M.q(comp, t + (o.dur || 0.76)), end]], 90);
    return layer;
};
M.phoneOut = function (layer, t, o) {
    o = o || {};
    var comp = layer.containingComp, p = M.tr(layer, "ADBE Position"), st = p.valueAtTime(t, false);
    M.key(p, [[M.q(comp, t), st], [M.q(comp, t + (o.dur || 1.32)), [st[0], st[1] - (o.dist || comp.height * 1.0)]]], 90);
    return layer;
};
// ролики листаются как в Reels: null-родитель сдвигается на step за 0.32 с в моменты times
M.reelsScroll = function (comp, layers, times, o) {
    o = o || {};
    var n = comp.layers.addNull(); M.name(n, "Reels scroll");
    n.inPoint = 0; n.outPoint = comp.duration;
    M.tr(n, "ADBE Position").setValue([0, 0]);
    M.tr(n, "ADBE Anchor Point").setValue([0, 0]);
    for (var i = 0; i < layers.length; i++) layers[i].parent = n;
    var step = o.step || 1473, d = o.dur || 0.32, keys = [];
    for (var k = 0; k < times.length; k++) {
        keys.push([M.q(comp, times[k]), [0, -step * k]]);
        keys.push([M.q(comp, times[k] + d), [0, -step * (k + 1)]]);
    }
    M.key(M.tr(n, "ADBE Position"), keys, 76);
    return n;
};
// сплющивание-растяжение логотипа (Pre-comp 7 Фрамбини): серия scale-ударов
M.squash = function (layer, t, o) {
    o = o || {};
    var comp = layer.containingComp, s = M.tr(layer, "ADBE Scale"), b = s.value;
    var seq = o.seq || [[100, 382], [100, -33], [363, 100], [4, 100]], st = o.step || 0.0834, d = o.dur || 0.25;
    // каждая фаза: из деформации в норму с изингом 90
    var keys = [];
    for (var i = 0; i < seq.length; i++) {
        keys.push([M.q(comp, t + i * st), [b[0] * seq[i][0] / 100, b[1] * seq[i][1] / 100]]);
    }
    keys.push([M.q(comp, t + (seq.length - 1) * st + d), b]);
    M.key(s, keys, 90);
    return layer;
};
// мягкий наезд (Ken Burns) на фото/видео
M.push = function (layer, t0, t1, from, to) {
    var s = M.tr(layer, "ADBE Scale"), b = s.value, comp = layer.containingComp;
    M.key(s, [[M.q(comp, t0), [b[0] * (from || 1), b[1] * (from || 1)]], [M.q(comp, t1), [b[0] * (to || 1.08), b[1] * (to || 1.08)]]], [33, 33]);
    return layer;
};

// ---------- шаблоны из твоих проектов ----------
// Скопировать слой из шаблонного .aep (сохраняет Animation Composer, Sapphire, экспрешены 1:1)
M.templateProject = function (aepPath) {
    M._tpl = M._tpl || {};
    if (M._tpl[aepPath]) return M._tpl[aepPath];
    var f = M.resolve(aepPath);
    if (!f) { M.log("NO TEMPLATE " + aepPath); return null; }
    var folder = app.project.importFile(new ImportOptions(f));
    folder.name = "_template " + f.displayName;
    M._tpl[aepPath] = folder;
    return folder;
};
M.fromTemplate = function (aepPath, compName, layerName, target, t) {
    var folder = M.templateProject(aepPath);
    if (!folder) return null;
    var src = null;
    function scan(fl) {
        for (var i = 1; i <= fl.numItems; i++) {
            var it = fl.item(i);
            if (it instanceof FolderItem) scan(it);
            else if (it instanceof CompItem && it.name === compName) src = it;
        }
    }
    scan(folder);
    if (!src) { M.log("NO COMP " + compName); return null; }
    for (var l = 1; l <= src.numLayers; l++) {
        if (src.layer(l).name === layerName) {
            src.layer(l).copyToComp(target);
            var nl = target.layer(1);
            var shift = t - src.layer(l).inPoint;
            nl.startTime += shift;
            return nl;
        }
    }
    M.log("NO LAYER " + layerName);
    return null;
};

// ---------- проверка ----------
M.report = function (comp) {
    return { comp: comp.name, layers: comp.numLayers, dur: comp.duration, log: M.LOG };
};
