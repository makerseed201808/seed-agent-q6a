import QtQuick
import QtQuick.Effects
import QtQuick.Shapes
import "."

// 涂鸦变变变：举起画 → 让它活过来（本地）或变成插画（云端）
Item {
    id: d
    visible: st.shot === "" && st.busy === ""

    // 1. 对准
    Item {
        visible: st.stage === "aim"
        anchors.fill: parent
        readonly property color dim: "#9016121f"
        Rectangle { width: 1920; height: 170; color: parent.dim }
        Rectangle { y: 900; width: 1920; height: 180; color: parent.dim }
        Rectangle { y: 170; width: 460; height: 730; color: parent.dim }
        Rectangle { x: 1460; y: 170; width: 460; height: 730; color: parent.dim }
        Shape {
            x: 460; y: 170; width: 1000; height: 730
            ShapePath {
                strokeColor: "#ffffff"; strokeWidth: 9; fillColor: "transparent"; strokeStyle: ShapePath.DashLine; dashPattern: [3, 2.4]; capStyle: ShapePath.RoundCap
                PathRectangle { width: 1000; height: 730; radius: 40 }
            }
        }
        Txt { anchors.horizontalCenter: parent.horizontalCenter; y: 950; text: "用深色的笔画在白纸上，把画放进框里"; color: "#ffffff"; font.pixelSize: 42 }
        Shutter { x: 1674; y: 440; enabled: st.count === 0; onClicked: booth.shoot() }
        Mascot { x: 70; y: 420; height: 430; mood: "curious"; gazeX: 1 }
    }

    // 2. 选玩法
    Item {
        visible: st.stage === "choose"
        anchors.fill: parent
        Panel {
            x: 90; y: 220; width: 900; height: 690; radius: 30
            rotation: -1.5
            Photo { x: 28; y: 28; width: 844; height: 634; source: st.stage === "choose" ? st.sticker : ""; radius: 14 }
        }
        Column {
            x: 1080; y: 230; spacing: 34
            Item {
                width: 750; height: 250
                scale: a1.pressed ? 0.97 : 1
                RectangularShadow { anchors.fill: k1; radius: 50; blur: 40; offset.y: 12; color: "#60ff5a36" }
                Rectangle { id: k1; anchors.fill: parent; radius: 50; color: Theme.orange }
                Icon { x: 54; y: 65; width: 120; height: 120; name: "sparkle"; color: "#ffffff"; weight: 1.8 }
                Txt { x: 220; y: 58; text: "让它活过来"; bold: true; font.pixelSize: 58; color: "#ffffff" }
                Txt { x: 220; y: 144; text: "剪下来，在草地上跳舞"; font.pixelSize: 36; color: "#ffffff" }
                MouseArea { id: a1; anchors.fill: parent; onClicked: booth.alive() }
            }
            Item {
                width: 750; height: 250
                scale: a2.pressed ? 0.97 : 1
                RectangularShadow { anchors.fill: k2; radius: 50; blur: 40; offset.y: 12; color: Theme.shade }
                Rectangle { id: k2; anchors.fill: parent; radius: 50; color: "#ffffff" }
                Icon { x: 54; y: 65; width: 120; height: 120; name: st.aiPhotos ? "brush" : "lock"; color: Theme.blue; weight: 1.8 }
                Txt { x: 220; y: 58; text: "变成插画"; bold: true; font.pixelSize: 58 }
                Txt { x: 220; y: 144; text: st.aiPhotos ? "请云端的画家照着画" : "要请老师先打开 AI 画"; font.pixelSize: 36; color: Theme.grey }
                MouseArea { id: a2; anchors.fill: parent; onClicked: st.aiPhotos ? booth.askDoodle() : (st.gate = "ai") }
            }
            Btn { icon: "redo"; text: "重新拍"; onClicked: booth.again() }
        }
    }

    // 3. 活过来啦
    Item {
        id: party
        visible: st.stage === "alive"
        anchors.fill: parent
        property real t: 0
        NumberAnimation on t { running: party.visible; from: 0; to: 2 * Math.PI; duration: 1500; loops: Animation.Infinite }
        Image { // 影子
            source: "../assets/mascot/m_shadow.png"; mipmap: true
            width: Math.min(820, art.width * 0.95) * (1 - 0.25 * actor.up); height: 100
            x: 800 - width / 2 + actor.dx; y: 940; opacity: 1 - 0.4 * actor.up
        }
        Item {
            id: actor
            readonly property real up: Math.abs(Math.sin(party.t))
            readonly property real dx: 150 * Math.sin(party.t / 1)
            x: 800 + dx; y: 992 - 150 * up
            Image {
                id: art
                source: st.stage === "alive" ? st.sticker : ""
                cache: false
                readonly property real k: Math.min(860 / Math.max(1, implicitWidth), 700 / Math.max(1, implicitHeight))
                width: implicitWidth * k; height: implicitHeight * k
                x: -width / 2; y: -height
                mipmap: true
                transform: [
                    Scale { origin.x: art.width / 2; origin.y: art.height; xScale: 1.10 - 0.16 * actor.up; yScale: 0.88 + 0.18 * actor.up },
                    Rotation { origin.x: art.width / 2; origin.y: art.height; angle: 9 * Math.cos(party.t) }
                ]
            }
        }
        Mascot { id: buddy; x: 1330; y: 420; height: 600; mood: "laugh"
            Timer { interval: 6900; repeat: true; triggeredOnStart: true; running: party.visible; onTriggered: buddy.dance += 1 } }
        Column {
            x: 56; y: 400; spacing: 28
            Shutter { onClicked: booth.snapAlive() }
            Btn { width: 190; icon: "redo"; onClicked: booth.again() }
        }
    }
    TopBar { title: "涂鸦变变变"; hint: st.stage === "aim" ? "把你的画举起来" : "" }
}
