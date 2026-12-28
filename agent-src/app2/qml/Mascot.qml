import QtQuick
import QtQuick.Shapes
import "."

// 种子菌。身体是图片（art/layers.py 从设计图拆出来的），五官是现画的，所以能做表情、眨眼、跟着人看、对口型。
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
    implicitHeight: 910
    implicitWidth: height * 718 / 910

    readonly property string face: phase === "sleep" ? "sleepy" : mood
    readonly property bool talking: phase === "speaking"
    // 每种心情：左眼、右眼（0 睁 1 笑弯 2 睡着）、眼睛大小、眉毛（-1 八字 0 没有 1 倒八字 2 挑眉）、嘴巴宽、上唇、下唇、歪头、腮红
    readonly property var table: ({
        neutral: [0, 0, 1, 0, 20, 17, 17, 0, 0], happy: [0, 0, 1.05, 0, 25, 5, 44, 0, 1], laugh: [1, 1, 1, 0, 33, 3, 64, 0, 1],
        sad: [0, 0, 0.96, -1, 19, -17, -17, 0, 0], surprised: [0, 0, 1.13, 2, 15, -22, 32, 0, 0], curious: [0, 0, 1.05, 2, 14, 7, 15, 5, 0],
        sleepy: [2, 2, 1, 0, 11, -6, 12, 0, 0], angry: [0, 0, 0.95, 1, 18, -13, -13, 0, 0], pout: [0, 0, 1, 0, 9, -13, 14, 0, 0.8],
        wink: [1, 0, 1.04, 0, 25, 5, 44, 3, 1], tilt: [0, 0, 1.04, 0, 23, 5, 36, 10, 0.7]
    })
    readonly property var f: table[face] || table.neutral
    readonly property bool cheer: dancing || face === "laugh" || face === "surprised"   // 两只手都举起来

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
        NumberAnimation { to: 1; duration: m.cheer || m.face === "happy" ? 420 : 1100; easing.type: Easing.InOutSine }
        NumberAnimation { to: -1; duration: m.cheer || m.face === "happy" ? 420 : 1100; easing.type: Easing.InOutSine }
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
                NumberAnimation { target: m; property: "sway"; to: 11; duration: 210; easing.type: Easing.InOutSine }
                NumberAnimation { target: m; property: "sway"; to: -11; duration: 420; easing.type: Easing.InOutSine }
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

    // ---- 手：平时叉腰，高兴时挥右手，大笑和跳舞时两只手都举起来
    property real liftL: cheer ? 1 : 0
    property real liftR: cheer || face === "happy" ? 1 : 0
    Behavior on liftL { enabled: !m.still; NumberAnimation { duration: 170; easing.type: Easing.OutQuad } }
    Behavior on liftR { enabled: !m.still; NumberAnimation { duration: 170; easing.type: Easing.OutQuad } }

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
        readonly property bool open: shut === 0
        rotation: open ? -3 : 0
        Item {
            visible: e.open
            anchors.fill: parent
            transform: Scale { origin.x: e.width / 2; origin.y: e.height * 0.56; xScale: e.grow; yScale: e.grow * (1 - 0.92 * m.blink) }
            Rectangle { width: e.width; height: width; radius: width / 2; color: "#242426"; antialiasing: true; transform: Scale { yScale: e.height / e.width } }
            Rectangle {
                x: e.width * 0.45 + m.gazeX * 3; y: e.height * 0.14 + m.gazeY * 3
                width: e.width * 0.38; height: width; radius: width / 2; color: "#fdfdfd"; antialiasing: true; transform: Scale { yScale: 1.28 }
            }
        }
        Shape {
            visible: !e.open
            anchors.fill: parent
            preferredRendererType: Shape.CurveRenderer
            ShapePath {
                strokeColor: "#242426"; strokeWidth: 9; fillColor: "transparent"; capStyle: ShapePath.RoundCap
                startX: 0; startY: e.shut === 1 ? 46 : 36
                PathQuad { x: e.width; y: e.shut === 1 ? 46 : 36; controlX: e.width / 2; controlY: e.shut === 1 ? 10 : 58 }
            }
        }
    }

    component Brow: Rectangle {
        property real tilt: 0
        width: 32; height: 7.5; radius: 3.75; color: "#242426"; antialiasing: true
        rotation: tilt
        Behavior on rotation { NumberAnimation { duration: 180 } }
    }

    component Cheek: Shape {
        width: 72; height: 40
        opacity: m.f[8]
        Behavior on opacity { NumberAnimation { duration: 200 } }
        ShapePath {
            strokeWidth: -1
            fillGradient: RadialGradient {
                centerX: 36; centerY: 20; centerRadius: 34; focalX: 36; focalY: 20
                GradientStop { position: 0; color: "#80ff7a4a" }
                GradientStop { position: 0.5; color: "#55ff7a4a" }
                GradientStop { position: 1; color: "#00ff7a4a" }
            }
            startX: 0; startY: 20
            PathArc { x: 72; y: 20; radiusX: 36; radiusY: 20 }
            PathArc { x: 0; y: 20; radiusX: 36; radiusY: 20 }
        }
    }

    Item {
        id: canvas
        width: 718; height: 910
        scale: m.height / 910
        transformOrigin: Item.TopLeft

        Layer { part: "shadow"; x: 0; y: 837; scale: 1 - 0.18 * m.hop; opacity: 1 - 0.35 * m.hop }

        Item {
            id: figure
            width: 718; height: 910
            y: -58 * m.hop
            transform: [
                Scale { origin.x: 365; origin.y: 872; yScale: 1 + 0.010 * m.breath + 0.03 * m.hop; xScale: 1 - 0.005 * m.breath },
                Rotation { origin.x: 365; origin.y: 872; angle: m.sway + m.f[7] * 0.2 + (m.phase === "listening" ? 1.2 * m.wag : 0) }
            ]
            Layer {
                part: "upL"; x: 71; y: 583; opacity: m.liftL
                transform: Rotation { origin.x: 250 - 71; origin.y: 668 - 583; angle: -34 * (1 - m.liftL) + (m.dancing ? -8 + 12 * m.wag : -5 + 5 * m.wag) }
            }
            Layer {
                part: "upR"; x: 435; y: 583; opacity: m.liftR
                transform: Rotation { origin.x: 480 - 435; origin.y: 668 - 583; angle: 34 * (1 - m.liftR) + (m.dancing ? 8 + 12 * m.wag : m.face === "happy" ? 8 + 11 * m.wag : 5 - 5 * m.wag) }
            }
            Layer { part: "armR"; x: 493; y: 625; opacity: 1 - m.liftR }
            Layer { part: "body"; x: 206; y: 612 }
            Layer { part: "armL"; x: 152; y: 623; opacity: 1 - m.liftL }

            // ---- 帽子和头是一整块，脖子藏在围巾后面，所以能歪头、点头
            Item {
                width: 718; height: 910
                y: -3 * m.breath
                transform: Rotation {
                    origin.x: 365; origin.y: 615
                    angle: m.f[7] * 0.8 + (m.dancing ? -0.45 * m.sway : m.phase === "thinking" ? 3 * m.wag : 0.7 * m.wag)
                    Behavior on angle { enabled: !m.still && !m.dancing; SmoothedAnimation { velocity: 45 } }
                }
                Layer { part: "top"; x: 25; y: 31 }
                Item {
                    id: head
                    width: 718; height: 910
                    x: m.gazeX * 9; y: m.gazeY * 5 + (m.phase === "thinking" ? -4 : 0)
                    Behavior on x { SmoothedAnimation { velocity: 60 } }
                    Behavior on y { SmoothedAnimation { velocity: 40 } }
                    Cheek { x: 240; y: 531 }
                    Cheek { x: 468; y: 529; scale: 0.92 }
                    Eye { x: 312; y: 466.5; width: 43; height: 71; shut: m.f[0]; grow: m.f[2] }
                    Eye { x: 457.5; y: 465.5; width: 37.5; height: 70; shut: m.f[1]; grow: m.f[2] }
                    Brow { visible: m.f[3] !== 0; x: 317; y: m.f[3] === 1 ? 461 : 451; tilt: m.f[3] === -1 ? -16 : m.f[3] === 1 ? 20 : -6 }
                    Brow { visible: m.f[3] !== 0; x: 461; y: m.f[3] === 1 ? 461 : 451; tilt: m.f[3] === -1 ? 16 : m.f[3] === 1 ? -20 : 8 }
                    Shape {
                        id: mouth
                        x: 410.5; y: m.f[5] < -8 && !m.talking ? 540 : 526
                        width: 1; height: 1
                        preferredRendererType: Shape.CurveRenderer
                        property real w: m.talking ? 17 + 6 * m.level : m.f[4]
                        property real t: m.talking ? 7 - 9 * m.level : m.f[5]
                        property real b: m.talking ? 14 + 46 * m.level : m.f[6]
                        Behavior on w { NumberAnimation { duration: 80 } }
                        Behavior on t { NumberAnimation { duration: 80 } }
                        Behavior on b { NumberAnimation { duration: 80 } }
                        ShapePath {
                            strokeColor: "#242426"; strokeWidth: 7; fillColor: "#7d2b22"
                            capStyle: ShapePath.RoundCap; joinStyle: ShapePath.RoundJoin
                            startX: -mouth.w; startY: 0
                            PathCubic { x: mouth.w; y: 0; control1X: -mouth.w * 0.8; control1Y: mouth.t; control2X: mouth.w * 0.8; control2Y: mouth.t }
                            PathCubic { x: -mouth.w; y: 0; control1X: mouth.w * 0.8; control1Y: mouth.b; control2X: -mouth.w * 0.8; control2Y: mouth.b }
                        }
                        // 舌头：嘴张大了才看得见
                        ShapePath {
                            strokeWidth: -1; fillColor: mouth.b > 30 ? "#ff8a70" : "transparent"
                            startX: -mouth.w * 0.5; startY: mouth.b * 0.58
                            PathCubic { x: mouth.w * 0.5; y: mouth.b * 0.58; control1X: -mouth.w * 0.32; control1Y: mouth.b * 0.40; control2X: mouth.w * 0.32; control2Y: mouth.b * 0.40 }
                            PathCubic { x: -mouth.w * 0.5; y: mouth.b * 0.58; control1X: mouth.w * 0.34; control1Y: mouth.b * 0.74; control2X: -mouth.w * 0.34; control2Y: mouth.b * 0.74 }
                        }
                    }
                }
            }
            Layer {
                part: "tail"; x: 428; y: 628
                transform: Rotation { origin.x: 478 - 428; origin.y: 648 - 628; angle: m.dancing ? 7 * m.wag : 0.8 * m.wag }
            }
            Layer { part: "band"; x: 209; y: 589 }
        }
    }
}
