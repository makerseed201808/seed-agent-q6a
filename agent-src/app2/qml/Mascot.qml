import QtQuick
import QtQuick.Shapes
import "."

// 种子菌。身体是图片，五官是现画的，所以能做表情、眨眼、跟着人看、对口型。
// mood: neutral happy laugh sad surprised curious sleepy angry pout wink tilt    phase: idle listening thinking speaking sleep boot
Item {
    id: m
    property string mood: "neutral"
    property string phase: "idle"
    property real level: 0          // 说话音量 0～1，对口型
    property real gazeX: 0          // 看向哪里 -1～1
    property real gazeY: 0
    property int dance: 0           // 数字一变就跳一段舞
    property bool still: false      // 导出静态图时关掉动画
    property bool dancing: false
    implicitHeight: 1390
    implicitWidth: height * 1000 / 1390

    readonly property string face: phase === "sleep" ? "sleepy" : mood
    readonly property bool talking: phase === "speaking"
    // 每种心情的五官参数：眼睛闭合度(左,右)、眼睛大小、眉毛(-1 八字 / 0 没有 / 1 倒八字 / 2 挑眉)、嘴巴宽、上唇、下唇、歪头
    readonly property var table: ({
        neutral: [0, 0, 1, 0, 40, 22, 34, 0], happy: [0, 0, 1.03, 0, 54, 8, 92, 0], laugh: [1, 1, 1, 0, 74, 6, 138, 0],
        sad: [0, 0, 0.98, -1, 40, -40, -30, 0], surprised: [0, 0, 1.16, 2, 34, -54, 66, 0], curious: [0, 0, 1.04, 2, 28, 14, 30, 5],
        sleepy: [2, 2, 1, 0, 24, -12, 24, 0], angry: [0, 0, 0.95, 1, 40, -26, -16, 0], pout: [0, 0, 1, 0, 22, -30, 32, 0],
        wink: [1, 0, 1.03, 0, 54, 8, 92, 3], tilt: [0, 0, 1.04, 0, 50, 10, 76, 15]
    })
    readonly property var f: table[face] || table.neutral

    onDanceChanged: if (dance > 0) danceAnim.restart()

    // ---- 小动作：呼吸、眨眼、左顾右盼
    property real breath: 0
    property real wag: 0
    property real blink: 0
    SequentialAnimation on breath {
        running: !m.still && m.visible; loops: Animation.Infinite
        NumberAnimation { to: 1; duration: m.phase === "sleep" ? 2200 : 1500; easing.type: Easing.InOutSine }
        NumberAnimation { to: 0; duration: m.phase === "sleep" ? 2200 : 1500; easing.type: Easing.InOutSine }
    }
    SequentialAnimation on wag {
        running: !m.still && m.visible; loops: Animation.Infinite
        NumberAnimation { to: 1; duration: 1100; easing.type: Easing.InOutSine }
        NumberAnimation { to: -1; duration: 1100; easing.type: Easing.InOutSine }
    }
    Timer {
        running: !m.still && m.visible; repeat: true; interval: 2600
        onTriggered: { interval = 1800 + Math.random() * 3200; blinkAnim.restart() }
    }
    SequentialAnimation {
        id: blinkAnim
        NumberAnimation { target: m; property: "blink"; to: 1; duration: 70 }
        NumberAnimation { target: m; property: "blink"; to: 0; duration: 110 }
    }
    // ---- 跳舞：左右摇摆 + 蹦跳
    property real sway: 0
    property real hop: 0
    SequentialAnimation {
        id: danceAnim
        PropertyAction { target: m; property: "dancing"; value: true }
        ParallelAnimation {
            SequentialAnimation {
                loops: 8
                NumberAnimation { target: m; property: "sway"; to: 13; duration: 210; easing.type: Easing.InOutSine }
                NumberAnimation { target: m; property: "sway"; to: -13; duration: 420; easing.type: Easing.InOutSine }
                NumberAnimation { target: m; property: "sway"; to: 0; duration: 210; easing.type: Easing.InOutSine }
            }
            SequentialAnimation {
                loops: 16
                NumberAnimation { target: m; property: "hop"; to: 1; duration: 200; easing.type: Easing.OutQuad }
                NumberAnimation { target: m; property: "hop"; to: 0; duration: 220; easing.type: Easing.InQuad }
            }
        }
        PropertyAction { target: m; property: "dancing"; value: false }
    }

    component Layer: Image {
        property string part
        source: "../assets/mascot/m_" + part + ".png"
        mipmap: true
        smooth: true
    }

    component Eye: Item {
        id: e
        property real shut: 0        // 0 睁开  1 笑成弯月  2 睡着
        property real grow: 1
        width: 108; height: 140
        readonly property bool open: shut === 0
        Item {
            visible: e.open
            anchors.fill: parent
            transform: Scale { origin.x: 54; origin.y: 78; xScale: e.grow; yScale: e.grow * (1 - 0.92 * m.blink) }
            Rectangle { width: 108; height: 108; radius: 54; color: Theme.ink; antialiasing: true; transform: Scale { yScale: 140 / 108 } }
            Rectangle { x: 15 + m.gazeX * 7; y: 19 + m.gazeY * 6; width: 42; height: 42; radius: 21; color: "#ffffff"; antialiasing: true }
            Rectangle { x: 66 + m.gazeX * 7; y: 92 + m.gazeY * 6; width: 20; height: 20; radius: 10; color: "#ccffffff"; antialiasing: true }
        }
        Shape {
            visible: !e.open
            anchors.fill: parent
            preferredRendererType: Shape.CurveRenderer
            ShapePath {
                strokeColor: Theme.ink; strokeWidth: 21; fillColor: "transparent"; capStyle: ShapePath.RoundCap
                startX: 8; startY: e.shut === 1 ? 88 : 70
                PathQuad { x: 100; y: e.shut === 1 ? 88 : 70; controlX: 54; controlY: e.shut === 1 ? 14 : 116 }
            }
        }
    }

    component Brow: Rectangle {
        property real tilt: 0
        width: 74; height: 17; radius: 8.5; color: Theme.ink; antialiasing: true
        rotation: tilt
        Behavior on rotation { NumberAnimation { duration: 180 } }
    }

    Item {
        id: canvas
        width: 1000; height: 1390
        scale: m.height / 1390
        transformOrigin: Item.TopLeft

        Layer { part: "shadow"; x: 170; y: 1238; scale: 1 - 0.18 * m.hop; opacity: 1 - 0.35 * m.hop }

        Item {
            id: figure
            width: 1000; height: 1390
            y: -90 * m.hop
            transform: [
                Rotation { origin.x: 500; origin.y: 1290; angle: m.sway + (m.f[7] * 0.5) + (m.phase === "listening" ? 1.5 * m.wag : 0) }
            ]
            Item {
                id: body
                width: 1000; height: 1390
                transform: Scale { origin.x: 500; origin.y: 1310; yScale: 1 + 0.012 * m.breath + 0.03 * m.hop; xScale: 1 - 0.006 * m.breath }
                Layer { part: "body"; x: 205; y: 710 }
                Layer {
                    part: "armL"; x: 119; y: 1007
                    transform: Rotation { origin.x: 175; origin.y: 60
                        angle: m.dancing ? 60 + 30 * m.wag : m.face === "laugh" || m.face === "surprised" ? 48 + 7 * m.wag : m.phase === "listening" ? 24 : 3 * m.wag
                        Behavior on angle { enabled: !m.dancing; SmoothedAnimation { velocity: 260 } } }
                }
                Layer {
                    part: "armR"; x: 681; y: 1007
                    transform: Rotation { origin.x: 25; origin.y: 60
                        angle: m.dancing ? -60 + 30 * m.wag : m.face === "laugh" || m.face === "surprised" ? -48 + 7 * m.wag : m.face === "happy" ? -52 + 16 * m.wag : 3 * m.wag
                        Behavior on angle { enabled: !m.dancing; SmoothedAnimation { velocity: 260 } } }
                }
                // ---- 脸
                Item {
                    id: head
                    width: 1000; height: 1390
                    x: m.gazeX * 16; y: m.gazeY * 10
                    Behavior on x { SmoothedAnimation { velocity: 90 } }
                    Behavior on y { SmoothedAnimation { velocity: 60 } }
                    Repeater {
                        model: [308, 692]
                        Shape {
                            required property real modelData
                            x: modelData - 70; y: 1024 - 50; width: 140; height: 100
                            opacity: m.face === "laugh" || m.face === "happy" || m.face === "wink" ? 1 : 0.75
                            ShapePath {
                                strokeWidth: -1
                                fillGradient: RadialGradient {
                                    centerX: 70; centerY: 50; centerRadius: 62; focalX: 70; focalY: 50
                                    GradientStop { position: 0; color: "#78ff5a36" }
                                    GradientStop { position: 0.45; color: "#58ff5a36" }
                                    GradientStop { position: 1; color: "#00ff5a36" }
                                }
                                startX: 0; startY: 50
                                PathArc { x: 140; y: 50; radiusX: 70; radiusY: 46 }
                                PathArc { x: 0; y: 50; radiusX: 70; radiusY: 46 }
                            }
                        }
                    }
                    Eye { x: 380 - 54; y: 950 - 70; shut: m.f[0]; grow: m.f[2] }
                    Eye { x: 620 - 54; y: 950 - 70; shut: m.f[1]; grow: m.f[2] }
                    Brow { visible: m.f[3] !== 0; x: 343; y: m.f[3] === 2 ? 838 : 856; tilt: m.f[3] === -1 ? -20 : m.f[3] === 1 ? 22 : -6 }
                    Brow { visible: m.f[3] !== 0; x: 583; y: m.f[3] === 2 ? 840 : 856; tilt: m.face === "curious" ? 20 : m.f[3] === -1 ? 20 : m.f[3] === 1 ? -22 : 6 }
                    Shape {
                        id: mouth
                        x: 500; y: 1040
                        width: 1; height: 1
                        preferredRendererType: Shape.CurveRenderer
                        property real w: m.talking ? 40 + 12 * m.level : m.f[4]
                        property real t: m.talking ? 12 - 16 * m.level : m.f[5]
                        property real b: m.talking ? 26 + 100 * m.level : m.f[6]
                        Behavior on w { NumberAnimation { duration: 80 } }
                        Behavior on t { NumberAnimation { duration: 80 } }
                        Behavior on b { NumberAnimation { duration: 80 } }
                        ShapePath {
                            strokeColor: "#7d2b22"; strokeWidth: 13; fillColor: "#7d2b22"
                            capStyle: ShapePath.RoundCap; joinStyle: ShapePath.RoundJoin
                            startX: -mouth.w; startY: 0
                            PathCubic { x: mouth.w; y: 0; control1X: -mouth.w * 0.8; control1Y: mouth.t; control2X: mouth.w * 0.8; control2Y: mouth.t }
                            PathCubic { x: -mouth.w; y: 0; control1X: mouth.w * 0.95; control1Y: mouth.b; control2X: -mouth.w * 0.95; control2Y: mouth.b }
                        }
                        // 舌头：嘴张大了才看得见
                        ShapePath {
                            strokeWidth: -1; fillColor: mouth.b > 62 ? "#ff8a70" : "transparent"
                            startX: -mouth.w * 0.56; startY: mouth.b * 0.60
                            PathCubic { x: mouth.w * 0.56; y: mouth.b * 0.60; control1X: -mouth.w * 0.36; control1Y: mouth.b * 0.40; control2X: mouth.w * 0.36; control2Y: mouth.b * 0.40 }
                            PathCubic { x: -mouth.w * 0.56; y: mouth.b * 0.60; control1X: mouth.w * 0.36; control1Y: mouth.b * 0.79; control2X: -mouth.w * 0.36; control2Y: mouth.b * 0.79 }
                        }
                    }
                }
            }
            // ---- 蘑菇帽和小芽
            Item {
                width: 1000; height: 1390
                y: -7 * m.breath
                transform: Rotation { origin.x: 500; origin.y: 830; angle: m.f[7] * 0.5 + 0.5 * m.wag }
                Layer {
                    part: "sprout"; x: 327; y: 100
                    transform: Rotation { origin.x: 153; origin.y: 205; angle: (m.dancing ? 16 : m.phase === "thinking" ? 11 : 4) * m.wag }
                }
                Layer { part: "cap"; x: 83; y: 282 }
            }
        }
    }
}
