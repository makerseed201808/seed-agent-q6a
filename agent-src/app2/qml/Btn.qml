import QtQuick
import QtQuick.Effects
import "."

// 大按钮。kind: primary 橙色（一屏一个） / blue / white / soft
Item {
    id: b
    property string text
    property string icon
    property string kind: "white"
    property int size: 40
    property bool on: false          // 开关类按钮的「已打开」
    readonly property bool down: tap.pressed
    readonly property color fg: kind === "primary" || kind === "blue" || on ? "#ffffff" : Theme.ink
    signal clicked
    signal pressStart
    signal pressEnd
    implicitWidth: text ? row.implicitWidth + 92 : implicitHeight
    implicitHeight: 112
    scale: down ? 0.95 : 1
    opacity: enabled ? 1 : 0.4
    Behavior on scale { NumberAnimation { duration: 110; easing.type: Easing.OutBack } }
    RectangularShadow {
        anchors.fill: bg
        radius: bg.radius
        blur: 30
        offset.y: 8
        color: b.kind === "primary" ? "#60ff5a36" : Theme.shade
        visible: b.kind !== "soft"
    }
    Rectangle {
        id: bg
        anchors.fill: parent
        radius: height / 2
        color: b.on || b.kind === "blue" ? Theme.blue : b.kind === "primary" ? Theme.orange : b.kind === "soft" ? Theme.sky : "#ffffff"
        Behavior on color { ColorAnimation { duration: 160 } }
    }
    Row {
        id: row
        anchors.centerIn: parent
        spacing: 18
        Icon {
            visible: b.icon !== ""
            name: b.icon
            color: b.kind === "white" && !b.on || b.kind === "soft" && !b.on ? Theme.blue : b.fg
            width: b.text ? b.size * 1.3 : b.height * 0.5
            height: width
            anchors.verticalCenter: parent.verticalCenter
        }
        Txt {
            visible: b.text !== ""
            text: b.text
            bold: true
            font.pixelSize: b.size
            color: b.fg
            anchors.verticalCenter: parent.verticalCenter
        }
    }
    MouseArea {
        id: tap
        anchors.fill: parent
        onClicked: b.clicked()
        onPressed: b.pressStart()
        onReleased: b.pressEnd()
        onCanceled: b.pressEnd()
    }
}
