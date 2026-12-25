import QtQuick
import QtQuick.Shapes

Item {
    id: s
    property color color: "#ffb020"
    Shape {
        width: 100; height: 100
        scale: s.width / 100
        transformOrigin: Item.TopLeft
        preferredRendererType: Shape.CurveRenderer
        ShapePath {
            strokeColor: s.color; strokeWidth: 9; fillColor: s.color; joinStyle: ShapePath.RoundJoin
            PathSvg { path: "M50 10 L62.3 36.1 L90.9 39.7 L69.9 59.5 L75.3 87.8 L50 74 L24.7 87.8 L30.1 59.5 L9.1 39.7 L37.7 36.1 Z" }
        }
        Behavior on scale { NumberAnimation { duration: 200 } }
    }
}
