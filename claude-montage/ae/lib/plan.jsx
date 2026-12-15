// plan.jsx — собирает ролик по плану E (plan.json от Claude). Требует montage.jsx.
// E = {
//   comp: {name, w, h, fps, dur}, prefix: "R1 · ",
//   voice: {file, db, srcIn},                         голос (лучше уже смонтированный voice_cut.wav)
//   music: {file, db},
//   scenes: [{t0, t1, file, fit:"cover"|"contain"|число, zoom, push:[from,to], x, y, mute,
//             phone:{file, in:t, out:t, scale}, jitter:true, pop:true, name}],
//   cards:  [{t0, t1, text, size, y, color, bg:[r,g,b], font, pop}],
//   subs:   {words:[[t0,t1,"слово"],...], maxWords, maxChars, mode, y, size, color, stroke, off:[[t0,t1],...]},
//   flash: [t,...], shake: [t,...], grain: {amount:12} | false,
//   sfx: [{t, file, db, name}],                        звуки в AE (или отдаём в Premiere через premiere_xml.py)
//   template: [{aep, comp, layer, t}]                  слои 1:1 из твоих проектов (Animation Composer и т.п.)
// }
M.buildPlan = function (E) {
    M.PREFIX = E.prefix || "C · ";
    var C = E.comp;
    var comp = M.comp(C.name, C.w, C.h, C.fps, C.dur);
    if (C.dur) comp.duration = C.dur;
    M.cleanup(comp, M.PREFIX);
    var made = [];

    // 1. сцены (снизу вверх: добавляем в обратном порядке, чтобы первая была ниже текста)
    var scenes = E.scenes || [];
    for (var i = 0; i < scenes.length; i++) {
        var s = scenes[i];
        if (s.color) {
            var bg = comp.layers.addSolid(s.color, M.PREFIX + "bg " + i, comp.width, comp.height, 1, s.t1 - s.t0);
            bg.inPoint = s.t0; bg.outPoint = s.t1; made.push(bg);
        }
        if (s.file) {
            var l = M.footage(comp, s.file, s.t0, s.t1, { fit: s.fit, zoom: s.zoom, x: s.x, y: s.y, srcIn: s.srcIn, mute: s.mute !== false, name: s.name || ("scene " + i) });
            if (!l) continue;
            if (s.push) M.push(l, s.t0, s.t1, s.push[0], s.push[1]);
            if (s.pop) M.popIn(l, s.t0, s.popOpts);
            if (s.jitter) M.jitter(l, s.jitterOpts);
            made.push(l);
        }
        if (s.phone) {
            var ph = M.footage(comp, s.phone.file, s.t0, s.t1, { fit: s.phone.scale || "contain", name: "phone " + i });
            if (ph) {
                if (s.phone.jitter !== false) M.jitter(ph);
                if (s.phone["in"] !== undefined) M.phoneIn(ph, s.phone["in"]);
                if (s.phone.out !== undefined) M.phoneOut(ph, s.phone.out);
                made.push(ph);
            }
        }
    }
    // 2. карточки с текстом
    var cards = E.cards || [];
    for (var c = 0; c < cards.length; c++) {
        var k = cards[c];
        if (k.bg) {
            var b = comp.layers.addSolid(k.bg, M.PREFIX + "card bg " + c, comp.width, comp.height, 1, k.t1 - k.t0);
            b.inPoint = k.t0; b.outPoint = k.t1;
        }
        var tl = M.text(comp, k.text, k.t0, k.t1, { size: k.size, y: k.y, color: k.color, font: k.font, name: "card " + c });
        if (k.pop !== false) M.popIn(tl, k.t0);
    }
    // 3. субтитры
    if (E.subs && E.subs.words) {
        var S = E.subs, off = S.off || [];
        // цвет субтитров по сцене: scene.subColor (чёрный на светлом, белый на тёмном)
        var colorAt = function (t) {
            for (var q = 0; q < scenes.length; q++) if (t >= scenes[q].t0 && t < scenes[q].t1 && scenes[q].subColor) return scenes[q].subColor;
            return S.color;
        };
        var subs = M.subtitles(comp, S.words, {
            maxWords: S.maxWords, maxChars: S.maxChars, mode: S.mode, lead: S.lead, hold: S.hold, lower: S.lower,
            text: { size: S.size, y: S.y, color: S.color, stroke: S.stroke, font: S.font, shadow: S.shadow },
            pop: S.pop,
            skip: function (a, b) { for (var o = 0; o < off.length; o++) if (a < off[o][1] && b > off[o][0]) return true; return false; }
        });
        for (var si = 0; si < subs.length; si++) {
            var col = colorAt(subs[si].inPoint);
            if (col) {
                var sp = subs[si].property("ADBE Text Properties").property("ADBE Text Document"), sd = sp.value;
                sd.fillColor = col; sp.setValue(sd);
            }
        }
    }
    // 4. шаблонные слои из твоих .aep
    var tp = E.template || [];
    for (var t = 0; t < tp.length; t++) {
        var nl = M.fromTemplate(tp[t].aep, tp[t].comp, tp[t].layer, comp, tp[t].t);
        if (nl) M.name(nl, "tpl " + tp[t].layer);
    }
    // 5. переходы / зерно
    var fl = E.flash || [];
    for (var f = 0; f < fl.length; f++) M.flash(comp, fl[f]);
    var sh = E.shake || [];
    for (var h = 0; h < sh.length; h++) M.shake(comp, sh[h], { sapphire: E.sapphire });
    if (E.grain) M.grain(comp, E.grain === true ? {} : E.grain);
    // 6. звук
    if (E.voice) M.audio(comp, E.voice.file, E.voice.t || 0, E.voice.db || 0, { srcIn: E.voice.srcIn, name: "VOICE" });
    if (E.music) M.audio(comp, E.music.file, 0, E.music.db || -22, { name: "MUSIC", len: comp.duration });
    var sx = E.sfx || [];
    for (var z = 0; z < sx.length; z++) M.audio(comp, sx[z].file, sx[z].t, sx[z].db || -6, { name: "sfx " + (sx[z].name || z) });

    comp.openInViewer();
    return M.report(comp);
};
