import QtQuick
import QtQuick.Effects
import "."

// 作品墙
Item {
    id: w
    visible: st.shot === ""
    TopBar { title: "作品墙"; hint: st.works.length > 0 ? st.works.length + " 件作品" : "" }
    GridView {
        anchors.fill: parent
        anchors.topMargin: 176; anchors.leftMargin: 60; anchors.rightMargin: 40
        cellWidth: 604; cellHeight: 430
        clip: true
        model: st.works
        delegate: Item {
            id: c
            required property var modelData
            required property int index
            width: 604; height: 430
            Item {
                x: 24; y: 16; width: 556; height: 360
                rotation: [-1.6, 1.1, -0.7, 1.8, -1.2][c.index % 5]
                scale: tap.pressed ? 0.96 : 1
                RectangularShadow { anchors.fill: im; blur: 30; offset.y: 10; radius: 4; color: Theme.shade }
                Image { id: im; anchors.fill: parent; source: c.modelData.url; asynchronous: true; sourceSize.width: 840; fillMode: Image.PreserveAspectFit; mipmap: true }
                MouseArea { id: tap; anchors.fill: parent; onClicked: booth.openWork(c.index) }
            }
            Txt { anchors.horizontalCenter: parent.horizontalCenter; y: 384; text: c.modelData.day; font.pixelSize: 30; color: Theme.grey }
        }
    }
    Column {
        visible: st.works.length === 0
        anchors.centerIn: parent
        anchors.verticalCenterOffset: 40
        spacing: 26
        Mascot { anchors.horizontalCenter: parent.horizontalCenter; height: 480; mood: "curious" }
        Txt { text: "还没有作品，先去拍一张吧！"; bold: true; font.pixelSize: 52 }
        Btn { anchors.horizontalCenter: parent.horizontalCenter; kind: "primary"; icon: "camera"; text: "去变身魔镜"; onClicked: booth.open("mirror") }
    }
}
