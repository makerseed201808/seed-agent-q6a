import QtQuick
import QtQuick.Effects
import "."

// 主页：左边和种子菌聊天，右边六个互动应用
Item {
    id: home
    readonly property var apps: [
        { id: "mirror", name: "变身魔镜" }, { id: "studio", name: "魔法照相馆" }, { id: "faces", name: "表情模仿秀" },
        { id: "comic", name: "四格漫画" }, { id: "doodle", name: "涂鸦变变变" }, { id: "wall", name: "作品墙" }]
    readonly property bool busy: st.phase === "speaking" || st.phase === "thinking"

    // ---------------- 顶栏
    Rectangle { width: 1920; height: 122; color: "#c8ffffff" }
    Image { x: 50; y: 24; height: 74; width: height * 886 / 222; source: "../assets/logo/logo-horizontal.png"; mipmap: true }
    Row {
        anchors.right: parent.right; anchors.rightMargin: 50
        y: 17
        spacing: 20
        // 大脑状态：点一下进设置，切换云端和本地
        Rectangle {
            height: 88; width: pill.width + 60; radius: 44; color: "#ffffff"
            MouseArea { anchors.fill: parent; onClicked: st.booth ? st.gate = "settings" : booth.open("settings") }
            Row {
                id: pill
                anchors.centerIn: parent
                spacing: 14
                readonly property bool cloud: st.brain === "cloud" && st.hasKey && st.online
                Icon { name: parent.cloud ? "cloud" : "chip"; color: parent.cloud ? Theme.blue : Theme.green; width: 46; height: 46; anchors.verticalCenter: parent.verticalCenter }
                Txt { text: parent.cloud ? "云端大脑" : st.brain === "cloud" ? "离线 · 本地大脑" : "本地大脑"; font.pixelSize: 32; anchors.verticalCenter: parent.verticalCenter }
            }
        }
        Btn { visible: !st.booth || !st.camera; implicitHeight: 88; implicitWidth: 88; icon: st.camera ? "camera" : "cameraOff"; onClicked: core.setCamera(!st.camera) }
        Btn { implicitHeight: 88; implicitWidth: 88; icon: "gear"; onClicked: st.booth ? st.gate = "settings" : booth.open("settings") }
        Btn { implicitHeight: 88; implicitWidth: 88; icon: "power"; onClicked: st.booth ? st.gate = "quit" : st.ask = "quit" }
    }

    // ---------------- 种子菌
    Mascot {
        id: seed
        x: 34; y: 176
        height: 740
        mood: st.mood; phase: st.phase; level: st.level; gazeX: st.gazeX; gazeY: st.gazeY; dance: st.dance
        MouseArea { anchors.fill: parent; onClicked: core.poke() }
    }
    // 听的时候，头顶的声波
    Row {
        x: seed.x + seed.width / 2 - width / 2; y: 152
        spacing: 12
        visible: st.phase === "listening"
        Repeater {
            model: 7
            Rectangle {
                required property int index
                width: 14; radius: 7; color: Theme.blue
                height: 20 + 64 * st.mic * (1 - Math.abs(index - 3) * 0.2)
                anchors.verticalCenter: parent.verticalCenter
                Behavior on height { NumberAnimation { duration: 90 } }
            }
        }
    }
    Repeater { // 睡着时飘出的 Z
        model: 3
        Txt {
            required property int index
            visible: st.phase === "sleep"
            text: "Z"; bold: true; color: Theme.blue
            font.pixelSize: 44 + index * 16
            x: 420 + index * 48; y: 330 - index * 66
            SequentialAnimation on opacity {
                running: st.phase === "sleep"; loops: Animation.Infinite
                PauseAnimation { duration: 400 * index }
                NumberAnimation { from: 0; to: 1; duration: 700 }
                NumberAnimation { to: 0; duration: 900 }
                PauseAnimation { duration: 400 * (3 - index) }
            }
        }
    }

    // ---------------- 说话气泡
    Item {
        id: bubble
        x: 556; y: 156; width: 524; height: 434
        RectangularShadow { anchors.fill: box; radius: 48; blur: 40; offset.y: 12; color: Theme.shade }
        Rectangle { x: -14; y: 292; width: 58; height: 58; rotation: 45; radius: 8; color: "#ffffff" }
        Rectangle { id: box; anchors.fill: parent; radius: 48; color: "#ffffff" }
        Txt {
            id: heardText
            x: 40; y: 30; width: parent.width - 80
            visible: st.heard !== ""
            text: "你说：" + st.heard
            color: Theme.blue; font.pixelSize: 30
            elide: Text.ElideRight
        }
        Photo {
            id: pic
            x: 40; y: heardText.visible ? 84 : 40
            width: 444; height: 230
            visible: st.picture !== ""
            source: st.picture
            radius: 24
            MouseArea { anchors.fill: parent; onClicked: st.zoom = st.picture }
        }
        Flickable {
            id: flick
            x: 40; width: parent.width - 80
            y: pic.visible ? pic.y + pic.height + 14 : heardText.visible ? 84 : 36
            height: parent.height - y - 30
            contentHeight: words.height
            clip: true
            interactive: contentHeight > height
            onContentHeightChanged: if (home.busy) contentY = Math.max(0, contentHeight - height)
            Txt {
                id: words
                width: flick.width
                height: Math.max(implicitHeight, flick.height)
                verticalAlignment: implicitHeight < flick.height ? Text.AlignVCenter : Text.AlignTop
                text: st.booted ? st.reply : st.bootText
                wrapMode: Text.Wrap
                bold: text.length < 26 && !pic.visible
                font.pixelSize: pic.visible ? 32 : text.length < 26 ? 52 : text.length < 46 ? 42 : 34
            }
        }
        // 正在想
        Row {
            anchors.centerIn: parent
            spacing: 22
            visible: st.phase === "thinking" && st.reply === ""
            Repeater {
                model: 3
                Rectangle {
                    required property int index
                    width: 30; height: 30; radius: 15; color: Theme.blue
                    SequentialAnimation on y {
                        running: st.phase === "thinking"; loops: Animation.Infinite
                        PauseAnimation { duration: 130 * index }
                        NumberAnimation { to: -26; duration: 260; easing.type: Easing.OutQuad }
                        NumberAnimation { to: 0; duration: 260; easing.type: Easing.InQuad }
                        PauseAnimation { duration: 130 * (3 - index) }
                    }
                }
            }
        }
        Txt { // 正在用什么工具
            anchors.horizontalCenter: parent.horizontalCenter
            y: parent.height - 88; width: parent.width - 80
            horizontalAlignment: Text.AlignHCenter
            visible: st.tool !== "" && st.reply === ""
            text: st.tool; color: Theme.grey; font.pixelSize: 30; elide: Text.ElideRight
        }
    }

    // ---------------- 可以这样问我
    Column {
        x: 580; y: 612; width: 500
        spacing: 14
        opacity: st.phase === "listening" ? 0.25 : 1
        Behavior on opacity { NumberAnimation { duration: 160 } }
        Repeater {
            model: st.chips
            Rectangle {
                required property var modelData
                width: Math.min(500, chip.implicitWidth + 68); height: 86; radius: 43
                color: tap.pressed ? Theme.sky : "#f0ffffff"
                border.color: "#b9d9ee"; border.width: 3
                Txt { id: chip; anchors.centerIn: parent; text: modelData; font.pixelSize: 34; color: Theme.blue }
                MouseArea { id: tap; anchors.fill: parent; enabled: st.booted; onClicked: core.ask(modelData) }
            }
        }
    }

    // ---------------- 说话按钮
    Txt {
        x: 50; width: 1030; y: 884
        horizontalAlignment: Text.AlignHCenter
        text: st.note; font.pixelSize: 30; color: Theme.grey
        visible: text !== "" && st.phase !== "speaking"
        style: Text.Outline; styleColor: "#c0ffffff"
    }
    Btn { x: 50; y: 930; implicitWidth: 118; implicitHeight: 118; icon: "wave"; on: st.handsfree; enabled: st.booted; onClicked: core.handsfree(!st.handsfree) }
    Btn {
        x: 192; y: 930
        implicitWidth: 746; implicitHeight: 118
        kind: "primary"; icon: "mic"; size: 48
        enabled: st.booted
        text: st.phase === "listening" && !st.handsfree ? "松开，我来回答" : "按住说话"
        onPressStart: core.pttDown()
        onPressEnd: core.pttUp()
    }
    Btn { x: 962; y: 930; implicitWidth: 118; implicitHeight: 118; icon: home.busy ? "stop" : "chat"; onClicked: home.busy ? core.interrupt() : (st.logOpen = true) }

    // ---------------- 六个应用
    Repeater {
        model: home.apps
        Item {
            id: card
            required property var modelData
            required property int index
            x: 1124 + (index % 2) * 382; y: 156 + Math.floor(index / 2) * 304
            width: 360; height: 284
            readonly property bool star: st.attract === index + 1
            scale: area.pressed ? 0.95 : 1
            Behavior on scale { NumberAnimation { duration: 120; easing.type: Easing.OutBack } }
            z: star ? 2 : 0
            SequentialAnimation on rotation {
                running: card.star; loops: Animation.Infinite; alwaysRunToEnd: true
                NumberAnimation { to: 2.4; duration: 130 }
                NumberAnimation { to: -2.4; duration: 260 }
                NumberAnimation { to: 0; duration: 130 }
                PauseAnimation { duration: 900 }
            }
            RectangularShadow { anchors.fill: bg; radius: 38; blur: 34; offset.y: 10; color: Theme.shade }
            Rectangle { anchors.fill: bg; anchors.margins: -9; radius: 47; color: Theme.orange; visible: card.star }
            Rectangle { id: bg; anchors.fill: parent; radius: 38; color: "#ffffff" }
            Photo { x: 14; y: 14; width: 332; height: 187; radius: 26; source: "../assets/cards/" + card.modelData.id + ".jpg" }
            Txt { anchors.horizontalCenter: parent.horizontalCenter; y: 212; text: card.modelData.name; bold: true; font.pixelSize: 40 }
            MouseArea { id: area; anchors.fill: parent; onClicked: booth.open(card.modelData.id) }
        }
    }
}
