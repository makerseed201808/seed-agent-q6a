import QtQuick
import QtQuick.Shapes
import "."

// 表情模仿秀：一个人玩五轮；两个人一左一右比三轮，还能测默契度
Item {
    id: g
    visible: st.shot === ""
    readonly property bool play: st.stage === "play"
    readonly property bool duo: play && st.pair

    TopBar { title: "表情模仿秀"; hint: st.tip !== "" ? st.tip : g.play ? "" : "学得越像，星星越多" }

    // 开始之前
    Panel {
        visible: !g.play
        x: 330; y: 190; width: 1260; height: 780
        Mascot { x: 60; y: 70; height: 640; mood: demo.moods[demo.i] }
        Timer {
            id: demo
            property var moods: ["laugh", "surprised", "pout", "wink", "tilt", "angry"]
            property int i: 0
            interval: 1100; repeat: true; running: g.visible && !g.play
            onTriggered: i = (i + 1) % moods.length
        }
        Txt { x: 590; y: 100; text: "跟我一起做表情"; bold: true; font.pixelSize: 68 }
        Txt { x: 590; y: 212; width: 620; wrapMode: Text.Wrap; lineHeight: 1.35; color: Theme.grey; font.pixelSize: 38; text: "一个人：比五个表情，拿星星。\n两个人：比三轮，再测测默契度！" }
        Btn { x: 590; y: 390; implicitHeight: 140; implicitWidth: 560; size: 54; kind: "primary"; icon: "play"; text: "一个人玩"; onClicked: booth.startFaces() }
        Btn { x: 590; y: 560; implicitHeight: 140; implicitWidth: 560; size: 54; kind: "blue"; icon: "people"; text: "两个人 PK"; onClicked: booth.startPair() }
    }

    // 题目：一个人时放左边，两个人时放中间
    Panel {
        visible: g.play && (!st.pair || st.round > 0)
        x: g.duo ? 765 : 56; y: g.duo ? 168 : 190
        width: g.duo ? 390 : 470; height: g.duo ? 500 : 720
        Mascot { anchors.horizontalCenter: parent.horizontalCenter; y: g.duo ? 18 : 30; height: g.duo ? 340 : 520; mood: st.target || "happy" }
        Txt {
            anchors.horizontalCenter: parent.horizontalCenter
            y: g.duo ? 366 : 574; text: st.targetName; bold: true; font.pixelSize: g.duo ? 56 : 64; color: Theme.blue
            onTextChanged: pop.restart()
            NumberAnimation on scale { id: pop; from: 1.5; to: 1; duration: 300; easing.type: Easing.OutBack }
        }
        Rectangle { // 剩余时间
            id: bar
            x: 50; y: parent.height - 48; width: parent.width - 100; height: 18; radius: 9; color: Theme.sky
            Rectangle { height: 18; radius: 9; width: bar.width * st.left; color: st.left < 0.3 ? Theme.orange : Theme.blue; Behavior on width { NumberAnimation { duration: 90 } } }
        }
    }

    // 两个人还没站好
    Rectangle {
        visible: g.duo && st.round === 0
        anchors.horizontalCenter: parent.horizontalCenter
        y: 760; width: 860; height: 130; radius: 65; color: "#f0ffffff"
        Txt { anchors.centerIn: parent; text: "一左一右站好，马上开始"; bold: true; font.pixelSize: 54 }
    }

    // 每一轮拿到的星星
    component Rounds: Rectangle {
        id: rs
        property var got: []
        property int n: 5
        property string name: ""
        property color team: Theme.blue
        width: list.width + 90; height: 104; radius: 52; color: "#eaffffff"
        Row {
            id: list
            anchors.centerIn: parent
            spacing: 34
            Rectangle {
                visible: rs.name !== ""
                width: 124; height: 66; radius: 33; color: rs.team
                anchors.verticalCenter: parent.verticalCenter
                Txt { anchors.centerIn: parent; text: rs.name; bold: true; font.pixelSize: 38; color: "#ffffff" }
            }
            Repeater {
                model: rs.n
                Row {
                    id: rr
                    required property int index
                    readonly property int v: index < rs.got.length ? rs.got[index] : -1
                    anchors.verticalCenter: parent.verticalCenter
                    spacing: 2
                    Repeater {
                        model: 3
                        Star { required property int index; width: 42; height: 42; color: rr.v > index ? Theme.gold : rr.index === st.round - 1 && rr.v < 0 ? "#9cc9e6" : Theme.line }
                    }
                }
            }
        }
    }
    Rounds { visible: g.play && !st.pair; x: 1020 - width / 2; y: 946; got: st.stars }
    Rounds { visible: g.duo; x: 480 - width / 2; y: 946; n: 3; got: st.stars; name: "蓝队" }
    Rounds { visible: g.duo; x: 1440 - width / 2; y: 946; n: 3; got: st.stars2; name: "橙队"; team: Theme.orange }

    // 分数条
    component Meter: Rectangle {
        id: mt
        property real value: 0
        property color team: Theme.blue
        y: 200; width: 116; height: 700; radius: 58; color: "#eaffffff"
        Rectangle {
            x: 14; width: 88; radius: 44
            height: Math.max(88, 672 * mt.value); y: 686 - height
            color: mt.value > 0.86 ? Theme.gold : mt.team
            Behavior on height { NumberAnimation { duration: 90 } }
            Behavior on color { ColorAnimation { duration: 120 } }
        }
        Rectangle { x: 14; width: 88; height: 5; y: 686 - 672 * 0.86; color: Theme.gold }
        Star { width: 64; height: 64; x: 26; y: 24; color: mt.value > 0.86 ? "#ffffff" : Theme.gold }
    }
    Meter { visible: g.duo; x: 64; value: st.score }
    Meter { visible: g.play; x: 1740; value: st.pair ? st.score2 : st.score; team: st.pair ? Theme.orange : Theme.blue }
}
