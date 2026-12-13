// Tom Noske AE — изинги по замерам motionmaxxing (приближение к Keyframe Velocity).
// Использование в своём JSX:  #include "tom_eases.jsx"
//   tomEase(layer.transform.scale, 1, 2, "softLand");
// k1, k2 — номера двух ключей одного движения.
var TOM_EASES = {
    softLand:   [10, 85],
    snapSettle: [5, 95],
    glide:      [20, 60],
    softInOut:  [60, 60],
    gentleIn:   [70, 10],
    accelExit:  [85, 5]
};

function tomEase(prop, k1, k2, name) {
    if (name === "cruise") {
        prop.setInterpolationTypeAtKey(k1, KeyframeInterpolationType.LINEAR, KeyframeInterpolationType.LINEAR);
        prop.setInterpolationTypeAtKey(k2, KeyframeInterpolationType.LINEAR, KeyframeInterpolationType.LINEAR);
        return;
    }
    var p = TOM_EASES[name];
    if (!p) { throw new Error("tomEase: unknown ease " + name); }
    var t = prop.propertyValueType;
    var dims = (t === PropertyValueType.TwoD || t === PropertyValueType.ThreeD) ? prop.value.length : 1;
    function arr(infl) { var a = []; for (var i = 0; i < dims; i++) { a.push(new KeyframeEase(0, infl)); } return a; }
    prop.setInterpolationTypeAtKey(k1, KeyframeInterpolationType.BEZIER, KeyframeInterpolationType.BEZIER);
    prop.setInterpolationTypeAtKey(k2, KeyframeInterpolationType.BEZIER, KeyframeInterpolationType.BEZIER);
    prop.setTemporalEaseAtKey(k1, prop.keyInTemporalEase(k1), arr(p[0]));
    prop.setTemporalEaseAtKey(k2, arr(p[1]), prop.keyOutTemporalEase(k2));
}
