// AE — выгрузить монтаж для Claude.jsx
// Выгружает весь монтаж открытого проекта в JSON: композиции, слои, тайминги,
// ключи с изингами, экспрешены, эффекты с параметрами, текст (шрифт, размер, цвет),
// маски, маркеры, пути исходников. Claude читает этот файл вместо того, чтобы гадать.
//
// Запуск вручную: File > Scripts > Run Script File... > этот файл.
// Запуск из Claude: python3 claude-montage/tools/ae.py export
// Результат: рядом с .aep файл «<имя проекта>.claude.json»
// (или путь из $.global.CLAUDE_EXPORT_OUT, если он задан).

(function () {
    var MAX_KEYS = 400;          // ключей на одно свойство (защита от запечённой анимации)
    var MAX_DEPTH = 12;

    // ---------- JSON (ExtendScript = ES3, JSON может не быть) ----------
    function esc(s) {
        s = String(s);
        var out = "";
        for (var i = 0; i < s.length; i++) {
            var c = s.charAt(i), code = s.charCodeAt(i);
            if (c === '"') out += '\\"';
            else if (c === "\\") out += "\\\\";
            else if (c === "\n") out += "\\n";
            else if (c === "\r") out += "\\r";
            else if (c === "\t") out += "\\t";
            else if (code < 32) out += "\\u" + ("000" + code.toString(16)).slice(-4);
            else out += c;
        }
        return '"' + out + '"';
    }
    function ser(v) {
        if (v === null || v === undefined) return "null";
        var t = typeof v;
        if (t === "number") return isFinite(v) ? String(Math.round(v * 10000) / 10000) : "null";
        if (t === "boolean") return v ? "true" : "false";
        if (t === "string") return esc(v);
        if (v instanceof Array) {
            var a = [];
            for (var i = 0; i < v.length; i++) a.push(ser(v[i]));
            return "[" + a.join(",") + "]";
        }
        var parts = [];
        for (var k in v) if (v.hasOwnProperty(k) && v[k] !== undefined) parts.push(esc(k) + ":" + ser(v[k]));
        return "{" + parts.join(",") + "}";
    }

    function r4(n) { return Math.round(n * 10000) / 10000; }
    function safe(fn, dflt) { try { return fn(); } catch (e) { return dflt; } }

    // ---------- значения свойств ----------
    function textDoc(td) {
        var o = {};
        o.text = safe(function () { return td.text; });
        o.font = safe(function () { return td.font; });
        o.fontFamily = safe(function () { return td.fontFamily; });
        o.fontStyle = safe(function () { return td.fontStyle; });
        o.fontSize = safe(function () { return td.fontSize; });
        o.applyFill = safe(function () { return td.applyFill; });
        o.fillColor = safe(function () { return td.applyFill ? td.fillColor : undefined; });
        o.applyStroke = safe(function () { return td.applyStroke; });
        o.strokeColor = safe(function () { return td.applyStroke ? td.strokeColor : undefined; });
        o.strokeWidth = safe(function () { return td.applyStroke ? td.strokeWidth : undefined; });
        o.tracking = safe(function () { return td.tracking; });
        o.leading = safe(function () { return td.autoLeading ? "auto" : td.leading; });
        o.justification = safe(function () {
            var j = td.justification;
            if (j === ParagraphJustification.LEFT_JUSTIFY) return "left";
            if (j === ParagraphJustification.RIGHT_JUSTIFY) return "right";
            if (j === ParagraphJustification.CENTER_JUSTIFY) return "center";
            return String(j);
        });
        o.allCaps = safe(function () { return td.allCaps; });
        o.fauxBold = safe(function () { return td.fauxBold; });
        o.fauxItalic = safe(function () { return td.fauxItalic; });
        o.boxText = safe(function () { return td.boxText; });
        o.boxSize = safe(function () { return td.boxText ? td.boxTextSize : undefined; });
        return o;
    }

    function val(p, v) {
        try {
            var vt = p.propertyValueType;
            if (vt === PropertyValueType.NO_VALUE || vt === PropertyValueType.CUSTOM_VALUE || vt === PropertyValueType.LAYER_INDEX && v === 0) return null;
            if (vt === PropertyValueType.TEXT_DOCUMENT) return textDoc(v);
            if (vt === PropertyValueType.SHAPE) return { shapeVertices: v.vertices.length, closed: v.closed };
            if (vt === PropertyValueType.MARKER) return { comment: v.comment, duration: v.duration };
            if (v instanceof Array) { var a = []; for (var i = 0; i < v.length; i++) a.push(r4(v[i])); return a; }
            if (typeof v === "number") return r4(v);
            return v;
        } catch (e) { return null; }
    }

    function interpName(t) {
        if (t === KeyframeInterpolationType.LINEAR) return "linear";
        if (t === KeyframeInterpolationType.BEZIER) return "bezier";
        if (t === KeyframeInterpolationType.HOLD) return "hold";
        return String(t);
    }
    function eases(arr) {
        var o = [];
        for (var i = 0; i < arr.length; i++) o.push([r4(arr[i].speed), r4(arr[i].influence)]);
        return o;
    }

    function propData(p, forceStatic) {
        var o = { n: p.name, m: p.matchName };
        var animated = safe(function () { return p.numKeys > 0; }, false);
        var expr = safe(function () { return p.canSetExpression && p.expression !== "" ? p.expression : null; }, null);
        if (expr) { o.expr = expr; o.exprOn = safe(function () { return p.expressionEnabled; }); }
        if (animated) {
            var keys = [], n = Math.min(p.numKeys, MAX_KEYS);
            for (var k = 1; k <= n; k++) {
                var kd = { t: r4(p.keyTime(k)), v: val(p, p.keyValue(k)) };
                safe(function () {
                    kd.i = interpName(p.keyInInterpolationType(k));
                    kd.o = interpName(p.keyOutInterpolationType(k));
                    if (kd.i === "bezier" || kd.o === "bezier") {
                        kd.ei = eases(p.keyInTemporalEase(k));
                        kd.eo = eases(p.keyOutTemporalEase(k));
                    }
                });
                keys.push(kd);
            }
            o.keys = keys;
            if (p.numKeys > MAX_KEYS) o.keysTruncated = p.numKeys;
        } else if (forceStatic || expr) {
            o.v = val(p, safe(function () { return p.value; }, null));
        }
        if (!animated && !expr && !forceStatic) return null;
        return o;
    }

    // groups где пишем все значения, даже статичные
    function isStaticGroup(mn) {
        return mn === "ADBE Transform Group" || mn === "ADBE Effect Parade" || mn === "ADBE Text Properties" ||
            mn === "ADBE Mask Parade" || mn === "ADBE Root Vectors Group" || mn === "ADBE Layer Styles" ||
            mn === "ADBE Material Options Group" || mn === "ADBE Audio Group";
    }

    // без замыканий внутри: в ExtendScript замыкания в рекурсии ломают локальные переменные
    function isModifiedProp(p) {
        try { return p.isModified || p.isTimeVarying || p.matchName === "ADBE Text Document"; } catch (e) { return true; }
    }
    function groupOff(p) { try { return p.enabled === false; } catch (e) { return false; } }
    function maskInfo(p, g) {
        try {
            if (p.parentProperty && p.parentProperty.matchName === "ADBE Mask Parade") {
                g.maskMode = String(p.maskMode); g.inverted = p.inverted;
            }
        } catch (e) {}
    }
    function isEffect(p) { try { return p.parentProperty && p.parentProperty.matchName === "ADBE Effect Parade"; } catch (e) { return false; } }

    function walk(group, depth, forceStatic) {
        var res = [];
        if (depth > MAX_DEPTH) return res;
        var n = group.numProperties;
        for (var wi = 1; wi <= n; wi++) {
            var wp = group.property(wi);
            if (!wp) continue;
            var wfs = forceStatic || isStaticGroup(wp.matchName);
            if (wp.propertyType === PropertyType.PROPERTY) {
                // внутри эффектов/шейпов/стилей: только изменённые от дефолта значения
                if (depth > 2 && !isModifiedProp(wp)) continue;
                var wd = propData(wp, wfs);
                if (wd) res.push(wd);
            } else {
                var sub = walk(wp, depth + 1, wfs);
                if (sub.length || isEffect(wp)) {
                    var g = { n: wp.name, m: wp.matchName, c: sub };
                    if (groupOff(wp)) g.off = true;
                    maskInfo(wp, g);
                    res.push(g);
                }
            }
        }
        return res;
    }

    // ---------- слои ----------
    function layerType(l) {
        if (l instanceof TextLayer) return "text";
        if (l instanceof ShapeLayer) return "shape";
        if (l instanceof CameraLayer) return "camera";
        if (l instanceof LightLayer) return "light";
        if (l.nullLayer) return "null";
        if (l.adjustmentLayer) return "adjustment";
        if (l.source instanceof CompItem) return "precomp";
        if (l.source && l.source.mainSource instanceof SolidSource) return "solid";
        if (l.source instanceof FootageItem) {
            if (l.source.mainSource.isStill) return "still";
            if (l.hasVideo) return "video";
            return "audio";
        }
        return "other";
    }

    function blend(l) {
        var m = safe(function () { return l.blendingMode; });
        for (var k in BlendingMode) if (BlendingMode[k] === m) return k;
        return String(m);
    }
    function matte(l) {
        var m = safe(function () { return l.trackMatteType; });
        if (m === TrackMatteType.NO_TRACK_MATTE || m === undefined) return undefined;
        for (var k in TrackMatteType) if (TrackMatteType[k] === m) {
            var o = { type: k };
            safe(function () { if (l.trackMatteLayer) o.layer = l.trackMatteLayer.index; });
            return o;
        }
        return undefined;
    }

    function layerData(l) {
        var o = {
            i: l.index, name: l.name, type: layerType(l),
            "in": r4(l.inPoint), "out": r4(l.outPoint), start: r4(l.startTime)
        };
        if (l.stretch !== 100) o.stretch = r4(l.stretch);
        if (!l.enabled) o.hidden = true;
        if (l.solo) o.solo = true;
        if (safe(function () { return l.locked; })) o.locked = true;
        if (safe(function () { return l.shy; })) o.shy = true;
        if (l.parent) o.parent = l.parent.index;
        if (safe(function () { return l.comment; })) o.comment = l.comment;
        if (safe(function () { return l.label; })) o.label = l.label;
        if (l.source) {
            o.src = l.source.name;
            o.srcId = l.source.id;
        }
        if (l.hasAudio !== undefined && l.hasAudio) {
            o.audio = true;
            if (!safe(function () { return l.audioEnabled; }, true)) o.audioOff = true;
        }
        var bm = blend(l); if (bm !== "NORMAL") o.blend = bm;
        var tm = matte(l); if (tm) o.matte = tm;
        if (safe(function () { return l.isTrackMatte; })) o.isMatte = true;
        if (safe(function () { return l.threeDLayer; })) o.threeD = true;
        if (safe(function () { return l.motionBlur; })) o.motionBlur = true;
        if (safe(function () { return l.timeRemapEnabled; })) o.timeRemap = true;
        if (safe(function () { return l.collapseTransformation; })) o.collapse = true;
        if (safe(function () { return l.frameBlendingType !== FrameBlendingType.NO_FRAME_BLEND; })) o.frameBlend = true;
        if (safe(function () { return l.quality === LayerQuality.DRAFT; })) o.draft = true;
        // маркеры слоя
        var mk = safe(function () { return l.property("ADBE Marker"); });
        if (mk && mk.numKeys) {
            o.markers = [];
            for (var k = 1; k <= mk.numKeys; k++) o.markers.push({ t: r4(mk.keyTime(k)), c: mk.keyValue(k).comment, d: r4(mk.keyValue(k).duration) });
        }
        o.props = walk(l, 0, false);
        return o;
    }

    // ---------- проект ----------
    var proj = app.project;
    var result = {
        exporter: "claude-montage 1.0",
        aeVersion: app.version,
        project: proj.file ? proj.file.fsName : null,
        exported: new Date().toString(),
        bitsPerChannel: proj.bitsPerChannel,
        fonts: [], effectsUsed: [], footage: [], comps: [], folders: []
    };

    var fonts = {}, effects = {};
    function collect(group) {
        for (var i = 0; i < group.length; i++) {
            var g = group[i];
            if (g.m && g.m === "ADBE Effect Parade" && g.c) for (var e = 0; e < g.c.length; e++) effects[g.c[e].m + " | " + g.c[e].n] = (effects[g.c[e].m + " | " + g.c[e].n] || 0) + 1;
            if (g.v && g.v.font) fonts[g.v.font + " " + Math.round(g.v.fontSize)] = 1;
            if (g.keys) for (var k = 0; k < g.keys.length; k++) if (g.keys[k].v && g.keys[k].v.font) fonts[g.keys[k].v.font + " " + Math.round(g.keys[k].v.fontSize)] = 1;
            if (g.c) collect(g.c);
        }
    }

    for (var i = 1; i <= proj.numItems; i++) {
        var it = proj.item(i);
        if (it instanceof FolderItem) {
            result.folders.push({ id: it.id, name: it.name, parent: it.parentFolder ? it.parentFolder.name : null });
        } else if (it instanceof FootageItem) {
            var f = { id: it.id, name: it.name, folder: it.parentFolder.name };
            safe(function () {
                if (it.mainSource instanceof SolidSource) { f.solid = it.mainSource.color; }
                else if (it.file) f.file = it.file.fsName;
                if (it.footageMissing) f.missing = true;
                f.w = it.width; f.h = it.height;
                if (!it.mainSource.isStill) { f.dur = r4(it.duration); f.fps = r4(it.frameRate); }
                f.still = it.mainSource.isStill;
                f.hasVideo = it.hasVideo; f.hasAudio = it.hasAudio;
            });
            result.footage.push(f);
        }
    }

    for (var j = 1; j <= proj.numItems; j++) {
        var c = proj.item(j);
        if (!(c instanceof CompItem)) continue;
        var cd = {
            id: c.id, name: c.name, folder: c.parentFolder.name,
            w: c.width, h: c.height, par: c.pixelAspect, fps: r4(c.frameRate),
            dur: r4(c.duration), bg: c.bgColor, workArea: [r4(c.workAreaStart), r4(c.workAreaDuration)],
            motionBlur: c.motionBlur, shutter: c.shutterAngle,
            usedIn: [], layers: []
        };
        safe(function () { cd.displayStart = r4(c.displayStartTime); });
        for (var u = 0; u < c.usedIn.length; u++) cd.usedIn.push(c.usedIn[u].name);
        var cm = safe(function () { return c.markerProperty; });
        if (cm && cm.numKeys) {
            cd.markers = [];
            for (var q = 1; q <= cm.numKeys; q++) cd.markers.push({ t: r4(cm.keyTime(q)), c: cm.keyValue(q).comment });
        }
        for (var L = 1; L <= c.numLayers; L++) {
            var ld = safe(function () { return layerData(c.layer(L)); }, { i: L, error: "read failed" });
            cd.layers.push(ld);
            if (ld.props) collect(ld.props);
        }
        result.comps.push(cd);
    }
    for (var fk in fonts) result.fonts.push(fk);
    for (var ek in effects) result.effectsUsed.push(ek + " x" + effects[ek]);

    // куда писать
    var outPath = $.global.CLAUDE_EXPORT_OUT;
    if (!outPath) {
        if (proj.file) outPath = proj.file.fsName.replace(/\.aep$/i, "") + ".claude.json";
        else outPath = Folder.desktop.fsName + "/монтаж для Claude.claude.json";
    }
    var out = new File(outPath);
    out.encoding = "UTF-8";
    out.lineFeed = "Unix";
    if (!out.open("w")) { alert("Не могу записать файл: " + outPath + "\nВключи Settings > Scripting & Expressions > Allow Scripts to Write Files."); return; }
    out.write(ser(result));
    out.close();
    $.global.CLAUDE_EXPORT_RESULT = outPath;
    if (!$.global.CLAUDE_QUIET) alert("Готово: монтаж выгружен для Claude\n" + outPath + "\n\nКомпозиций: " + result.comps.length + ", исходников: " + result.footage.length);
})();
