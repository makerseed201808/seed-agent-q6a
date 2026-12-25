import QtQuick
import QtQuick.Effects
import "."

// 互动页面的顶部：返回 + 标题 + 工坊 logo
Item {
    id: t
    property string title
    property string hint
    width: 1920; height: 150
    Btn { x: 40; y: 28; icon: "back"; onClicked: booth.home() }
    Item {
        x: 176; y: 28; height: 112; width: row.width + 84
        RectangularShadow { anchors.fill: bg; radius: 56; blur: 30; offset.y: 8; color: Theme.shade }
        Rectangle { id: bg; anchors.fill: parent; radius: 56; color: "#ffffff" }
        Row {
            id: row
            anchors.centerIn: parent
            spacing: 26
            Txt { text: t.title; bold: true; font.pixelSize: 46; anchors.verticalCenter: parent.verticalCenter }
            Txt { visible: text !== ""; text: t.hint; font.pixelSize: 32; color: Theme.grey; anchors.verticalCenter: parent.verticalCenter }
        }
    }
    Item {
        anchors.right: parent.right; anchors.rightMargin: 40
        y: 28; height: 112; width: 320
        RectangularShadow { anchors.fill: lb; radius: 40; blur: 30; offset.y: 8; color: Theme.shade }
        Rectangle { id: lb; anchors.fill: parent; radius: 40; color: "#ffffff" }
        Image { anchors.centerIn: parent; height: 64; width: height * 886 / 222; source: "../assets/logo/logo-horizontal.png"; mipmap: true }
    }
}
