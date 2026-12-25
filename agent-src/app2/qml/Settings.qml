import QtQuick
import "."

// 设置（老师用）
Item {
    id: s
    readonly property var info: st.info ? JSON.parse(st.info) : ({})
    Timer { interval: 3000; repeat: true; running: s.visible; onTriggered: core.refreshInfo() }
    TopBar { title: "设置"; hint: "给老师用" }

    component Row1: Item {
        id: r
        property string icon
        property string title
        property string note
        default property alias tail: slot.data
        width: 1130; height: 157
        Icon { x: 44; anchors.verticalCenter: parent.verticalCenter; width: 76; height: 76; name: r.icon; color: Theme.blue }
        Txt { x: 158; y: 24; text: r.title; bold: true; font.pixelSize: 44 }
        Txt { x: 158; y: 88; width: 640; text: r.note; font.pixelSize: 30; color: Theme.grey; elide: Text.ElideRight }
        Item { id: slot; anchors.right: parent.right; anchors.rightMargin: 40; anchors.verticalCenter: parent.verticalCenter; width: childrenRect.width; height: childrenRect.height }
    }
    component Toggle: Rectangle {
        id: t
        property bool on
        signal flip
        width: 180; height: 96; radius: 48
        color: on ? Theme.blue : "#c5d0da"
        Behavior on color { ColorAnimation { duration: 150 } }
        Rectangle { width: 80; height: 80; radius: 40; y: 8; x: t.on ? 92 : 8; color: "#ffffff"; Behavior on x { NumberAnimation { duration: 170; easing.type: Easing.OutBack } } }
        MouseArea { anchors.fill: parent; onClicked: t.flip() }
    }
    component Rule: Rectangle { x: 44; width: 1042; height: 3; color: Theme.sky }

    Panel {
        x: 60; y: 186; width: 1130; height: 830
        Column {
            y: 14
            Row1 {
                icon: "cloud"; title: "大脑"
                note: st.brain === "cloud" ? (st.hasKey ? "云端 " + st.brainName + "，断网自动用本地" : "还没有设置密钥，先用本地") : st.localBad ? "没有醒来，先用云端顶上。重启板子可以恢复" : "完全离线，在 NPU 上运行"
                Rectangle {
                    width: 340; height: 96; radius: 48; color: Theme.sky
                    Repeater {
                        model: [{ id: "cloud", name: "云端" }, { id: "local", name: "本地" }]
                        Rectangle {
                            required property var modelData
                            required property int index
                            x: 6 + index * 164; y: 6; width: 164; height: 84; radius: 42
                            color: st.brain === modelData.id ? Theme.blue : "transparent"
                            Txt { anchors.centerIn: parent; text: modelData.name; bold: true; font.pixelSize: 36; color: st.brain === modelData.id ? "#ffffff" : Theme.grey }
                            MouseArea { anchors.fill: parent; onClicked: core.setBrain(modelData.id) }
                        }
                    }
                }
            }
            Rule {}
            Row1 {
                icon: "brush"; title: "AI 画照片"
                note: st.aiPhotos ? "今天还能画 " + st.aiLeft + " 张" : "打开后，照片会发到阿里云画图"
                Row {
                    spacing: 16
                    Row { // 每天最多画几张：一张约 0.2 元，防止活动时超支
                        visible: st.aiPhotos
                        anchors.verticalCenter: parent.verticalCenter
                        spacing: 8
                        Btn { implicitWidth: 92; implicitHeight: 92; kind: "soft"; icon: "minus"; onClicked: core.changeAiLimit(-50) }
                        Item {
                            width: 190; height: 92
                            Txt { anchors.horizontalCenter: parent.horizontalCenter; y: 4; text: st.aiLimit + " 张"; bold: true; font.pixelSize: 38 }
                            Txt { anchors.horizontalCenter: parent.horizontalCenter; y: 52; text: "每天最多"; font.pixelSize: 26; color: Theme.grey }
                        }
                        Btn { implicitWidth: 92; implicitHeight: 92; kind: "soft"; icon: "plus"; onClicked: core.changeAiLimit(50) }
                    }
                    Toggle { on: st.aiPhotos; onFlip: st.aiPhotos ? core.setAiPhotos(false) : (st.gate = "ai") }
                }
            }
            Rule {}
            Row1 {
                icon: "people"; title: "摊位模式"
                note: st.booth ? "开机自动运行，作品 30 分钟后自动删除" : "摆摊时打开：自动招呼、自动回主页"
                Toggle { on: st.booth; onFlip: core.setBooth(!st.booth) }
            }
            Rule {}
            Row1 { icon: st.camera ? "camera" : "cameraOff"; title: "摄像头"; note: st.cameraText; Toggle { on: st.camera; onFlip: core.setCamera(!st.camera) } }
            Rule {}
            Row1 {
                icon: "volume"; title: "音量"; note: st.volume + "%"
                Row {
                    spacing: 26
                    Btn { kind: "soft"; implicitHeight: 96; icon: "minus"; onClicked: core.setVolume(st.volume - 10) }
                    Rectangle {
                        width: 250; height: 26; radius: 13; color: Theme.sky; anchors.verticalCenter: parent.verticalCenter
                        Rectangle { height: 26; radius: 13; width: Math.max(26, 250 * st.volume / 100); color: Theme.blue; Behavior on width { NumberAnimation { duration: 120 } } }
                    }
                    Btn { kind: "soft"; implicitHeight: 96; icon: "plus"; onClicked: core.setVolume(st.volume + 10) }
                }
            }
        }
    }
    Panel {
        x: 1230; y: 186; width: 630; height: 830
        Image { anchors.horizontalCenter: parent.horizontalCenter; y: 56; height: 240; width: height * 462 / 513; source: "../assets/logo/logo-square.png"; mipmap: true }
        Txt { anchors.horizontalCenter: parent.horizontalCenter; y: 318; text: "种子菌 " + st.version; bold: true; font.pixelSize: 46 }
        Txt { anchors.horizontalCenter: parent.horizontalCenter; y: 384; text: "Radxa Dragon Q6A"; font.pixelSize: 32; color: Theme.grey }
        Btn { anchors.horizontalCenter: parent.horizontalCenter; y: 694; implicitHeight: 104; kind: "soft"; icon: "trash"; text: "清空作品墙"; size: 34; onClicked: booth.clearWorks() }
        Column {
            x: 56; y: 462; width: 518; spacing: 4
            Repeater {
                model: Object.keys(s.info)
                Item {
                    required property var modelData
                    width: 518; height: 52
                    Txt { text: modelData; font.pixelSize: 32; color: Theme.grey }
                    Txt { anchors.right: parent.right; width: 350; horizontalAlignment: Text.AlignRight; elide: Text.ElideRight; text: s.info[modelData]; font.pixelSize: 32 }
                }
            }
        }
    }
}
