import QtQuick
import QtQuick.Effects
import "."

// 白色圆角卡片
Item {
    id: p
    property real radius: 44
    property color color: "#ffffff"
    default property alias content: inner.data
    RectangularShadow { anchors.fill: bg; radius: p.radius; blur: 46; offset.y: 14; color: Theme.shade }
    Rectangle { id: bg; anchors.fill: parent; radius: p.radius; color: p.color }
    Item { id: inner; anchors.fill: parent }
}
