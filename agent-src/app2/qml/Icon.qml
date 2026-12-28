import QtQuick
import QtQuick.Shapes
import "."

// 线条图标，24x24 的网格
Item {
    id: r
    property string name
    property color color: Theme.ink
    property real weight: 2.2
    readonly property var paths: ({
        back: "M15 5 L8 12 L15 19", next: "M9 5 L16 12 L9 19", close: "M6 6 L18 18 M18 6 L6 18", check: "M5 12.5 L10 17.5 L19 7",
        camera: "M3.5 8 H7 L9 5 H15 L17 8 H20.5 V19 H3.5 Z M12 9.5 a3.6 3.6 0 1 0 0.01 0",
        cameraOff: "M3.5 8 H7 L9 5 H15 L17 8 H20.5 V19 H3.5 Z M4 3 L20 21",
        gear: "M12 5.6 a6.4 6.4 0 1 0 0.01 0 M12 9.4 a2.6 2.6 0 1 0 0.01 0 M12 2.4 V5.4 M12 18.6 V21.6 M2.4 12 H5.4 M18.6 12 H21.6 M5.2 5.2 L7.3 7.3 M16.7 16.7 L18.8 18.8 M5.2 18.8 L7.3 16.7 M16.7 7.3 L18.8 5.2",
        mic: "M12 3 a3 3 0 0 1 3 3 v5 a3 3 0 0 1 -6 0 v-5 a3 3 0 0 1 3 -3 M5.5 11 a6.5 6.5 0 0 0 13 0 M12 17.5 V21 M8.5 21 H15.5",
        wave: "M4 10 V14 M8 7 V17 M12 4 V20 M16 7 V17 M20 10 V14", chat: "M4 5 H20 V16 H11.5 L7.5 20 V16 H4 Z", stop: "M7.5 7.5 H16.5 V16.5 H7.5 Z",
        heart: "M12 20 C5 15 3 11.6 3 8.6 A4.6 4.6 0 0 1 12 7 A4.6 4.6 0 0 1 21 8.6 C21 11.6 19 15 12 20 Z",
        redo: "M19 12.5 a7 7 0 1 1 -2.3 -5.4 M19 3.5 V7.6 H14.9", undo: "M5 12.5 a7 7 0 1 0 2.3 -5.4 M5 3.5 V7.6 H9.1",
        trash: "M4.5 7 H19.5 M9 7 V4.5 H15 V7 M6.8 7 L7.8 20 H16.2 L17.2 7 M10.5 11 V16 M13.5 11 V16",
        qr: "M4 4 H10 V10 H4 Z M14 4 H20 V10 H14 Z M4 14 H10 V20 H4 Z M14 14 H16.5 V16.5 M20 14 V16.5 M14 20 H16.5 M20 19.5 V20",
        home: "M4 11 L12 4 L20 11 M6 10 V20 H18 V10 M10 20 V14 H14 V20", play: "M8 5 L19 12 L8 19 Z",
        sparkle: "M12 3 L13.9 10.1 L21 12 L13.9 13.9 L12 21 L10.1 13.9 L3 12 L10.1 10.1 Z", brush: "M20 4 C15 6 10.5 10 9 13 L11 15 C14 13.5 18 9 20 4 M8.5 14 C6 14 5 16 5 18.5 C5 19.5 4 20 4 20 C7 20.8 11 19.5 10.5 15.8",
        cloud: "M7.2 18.5 a4.4 4.4 0 0 1 -0.6 -8.7 a6 6 0 0 1 11.4 1 a3.9 3.9 0 0 1 -0.8 7.7 Z", cloudOff: "M7.2 18.5 a4.4 4.4 0 0 1 -0.6 -8.7 a6 6 0 0 1 11.4 1 a3.9 3.9 0 0 1 -0.8 7.7 Z M4 4 L20 21",
        chip: "M7 7 H17 V17 H7 Z M10 3.5 V7 M14 3.5 V7 M10 17 V20.5 M14 17 V20.5 M3.5 10 H7 M3.5 14 H7 M17 10 H20.5 M17 14 H20.5",
        volume: "M4 10 V14 H8 L13 18 V6 L8 10 Z M16 9 a4 4 0 0 1 0 6 M18.5 6.5 a8 8 0 0 1 0 11", power: "M12 3.5 V12 M7 6.8 a7.6 7.6 0 1 0 10 0",
        zoom: "M4 9 V4 H9 M15 4 H20 V9 M20 15 V20 H15 M9 20 H4 V15", people: "M9 11.5 a3.4 3.4 0 1 0 -0.01 0 M3 20 a6 6 0 0 1 12 0 M16 11.5 a3 3 0 1 0 -0.8 -5.8 M17 14.4 a5.4 5.4 0 0 1 4 5.6",
        plus: "M12 5 V19 M5 12 H19", minus: "M5 12 H19", wifi: "M2.8 9.6 a13 13 0 0 1 18.4 0 M6 13.2 a8.5 8.5 0 0 1 12 0 M9.2 16.6 a4 4 0 0 1 5.6 0 M12 19.8 h0.01",
        lock: "M6 11 H18 V20 H6 Z M8.5 11 V8 a3.5 3.5 0 0 1 7 0 V11"
    })
    implicitWidth: 56
    implicitHeight: 56
    Shape {
        width: 24; height: 24
        scale: r.width / 24
        transformOrigin: Item.TopLeft
        preferredRendererType: Shape.CurveRenderer
        ShapePath {
            strokeColor: r.color
            strokeWidth: r.weight
            fillColor: r.name === "stop" || r.name === "play" ? r.color : "transparent"
            capStyle: ShapePath.RoundCap
            joinStyle: ShapePath.RoundJoin
            PathSvg { path: r.paths[r.name] || "" }
        }
    }
}
