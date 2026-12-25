import QtQuick
import "."

// 圆角图片：四个角用同色的边框盖住，不需要遮罩，省 GPU
Item {
    id: r
    property alias source: im.source
    property alias fillMode: im.fillMode
    property alias status: im.status
    property real radius: 28
    property color frame: "#ffffff"
    property real edge: 10
    Image {
        id: im
        anchors.fill: parent
        anchors.margins: 1
        fillMode: Image.PreserveAspectCrop
        asynchronous: !String(source).startsWith("image:")
        cache: !String(source).startsWith("image:")
        sourceSize.width: Math.min(1920, r.width * 1.5)
        mipmap: true
        clip: true
    }
    Rectangle {
        anchors.fill: parent
        anchors.margins: -r.edge
        color: "transparent"
        border.color: r.frame
        border.width: r.edge + 1.5
        radius: r.radius + r.edge
    }
}
