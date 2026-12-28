import QtQuick
import QtQuick.Effects
import "."

// 四格漫画：选故事 → 拍四张 → 出一页漫画
Item {
    id: c
    visible: st.shot === "" && st.busy === ""
    readonly property bool shoot: st.stage === "shoot"
    readonly property var panel: shoot && st.story.panels ? st.story.panels[Math.max(0, Math.min(3, st.round - 1))] : ({ pose: "", text: "", mood: "happy" })
    readonly property var moods: ["laugh", "pout", "surprised", "curious", "happy"]

    TopBar { title: "四格漫画"; hint: c.shoot ? st.story.title : "你来当主角" }

    // 选故事
    Grid {
        visible: st.stage === "pick"
        x: 70; y: 196
        columns: 3; spacing: 34
        Repeater {
            model: st.stories.concat(["编一个新故事"])
            Item {
                id: s
                required property var modelData
                required property int index
                readonly property bool fresh: index === st.stories.length
                width: 570; height: 400
                scale: tap.pressed ? 0.96 : 1
                Behavior on scale { NumberAnimation { duration: 120; easing.type: Easing.OutBack } }
                RectangularShadow { anchors.fill: bg; radius: 44; blur: 40; offset.y: 12; color: Theme.shade }
                Rectangle { id: bg; anchors.fill: parent; radius: 44; color: s.fresh ? Theme.orange : "#ffffff" }
                Mascot { visible: !s.fresh; x: 26; y: 60; height: 284; still: true; mood: c.moods[s.index % 5] }
                Icon { visible: s.fresh; x: 70; y: 110; width: 170; height: 170; name: "sparkle"; color: "#ffffff"; weight: 1.6 }
                Txt {
                    x: 268; width: 290; height: parent.height
                    readonly property int half: Math.ceil(s.modelData.length / 2)
                    verticalAlignment: Text.AlignVCenter
                    text: s.modelData.length > 5 ? s.modelData.slice(0, half) + "\n" + s.modelData.slice(half) : s.modelData
                    bold: true; font.pixelSize: 54; color: s.fresh ? "#ffffff" : Theme.ink
                }
                MouseArea { id: tap; anchors.fill: parent; onClicked: booth.startComic(s.fresh ? -1 : s.index) }
            }
        }
    }

    // 拍摄
    Panel {
        visible: c.shoot
        x: 40; y: 180; width: 460; height: 640
        Txt { x: 44; y: 34; text: "第 " + st.round + " 格"; bold: true; font.pixelSize: 44; color: Theme.blue }
        Mascot { anchors.horizontalCenter: parent.horizontalCenter; y: 92; height: 290; mood: c.panel.mood }
        Txt { x: 36; width: 388; y: 398; horizontalAlignment: Text.AlignHCenter; wrapMode: Text.Wrap; text: c.panel.pose; bold: true; font.pixelSize: 44 }
        Rectangle {
            x: 30; y: 524; width: 400; height: 90; radius: 30; color: Theme.sky
            Txt { anchors.fill: parent; anchors.margins: 14; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter; text: "“" + c.panel.text + "”"; font.pixelSize: 34; minimumPixelSize: 26; fontSizeMode: Text.HorizontalFit; color: Theme.blue }
        }
    }
    Shutter { visible: c.shoot; x: 1670; y: 400; enabled: st.count === 0; onClicked: booth.shoot() }
    Row {
        visible: c.shoot
        x: 548; y: 860; spacing: 22
        Repeater {
            model: 4
            Rectangle {
                required property int index
                width: 300; height: 172; radius: 14
                color: index < st.panels.length ? "#ffffff" : "#b0ffffff"
                border.color: index === st.round - 1 ? Theme.blue : "#ffffff"; border.width: 7
                Image { anchors.fill: parent; anchors.margins: 7; source: index < st.panels.length ? st.panels[index] : ""; cache: false; mipmap: true }
                Txt { anchors.centerIn: parent; visible: index >= st.panels.length; text: index + 1; bold: true; font.pixelSize: 72; color: Theme.blue }
            }
        }
    }
    Btn { visible: c.shoot && st.round > 1; x: 1650; y: 640; implicitWidth: 230; icon: "undo"; text: "重拍"; size: 36; onClicked: booth.undoComic() }
}
