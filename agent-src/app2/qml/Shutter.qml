import QtQuick
import QtQuick.Effects
import "."

// 拍照按钮：白圈 + 橙色圆
Item {
    id: s
    signal clicked
    width: 190; height: 190
    opacity: enabled ? 1 : 0.4
    scale: tap.pressed ? 0.92 : 1
    Behavior on scale { NumberAnimation { duration: 110; easing.type: Easing.OutBack } }
    RectangularShadow { anchors.fill: ring; radius: 95; blur: 40; offset.y: 8; color: "#50000000" }
    Rectangle { id: ring; anchors.fill: parent; radius: 95; color: "#ffffff" }
    Rectangle { anchors.fill: parent; anchors.margins: 15; radius: 80; color: Theme.orange }
    Icon { anchors.centerIn: parent; width: 92; height: 92; name: "camera"; color: "#ffffff"; weight: 2 }
    MouseArea { id: tap; anchors.fill: parent; onClicked: s.clicked() }
}
