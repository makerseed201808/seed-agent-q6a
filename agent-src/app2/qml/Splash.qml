import QtQuick
import "."

// 开机画面：工坊 logo 淡入，橙色线展开（和工坊视频的片头一样）
Rectangle {
    id: s
    anchors.fill: parent
    color: "#ffffff"
    property real t: 0
    property bool over: false
    opacity: over ? 0 : 1
    visible: opacity > 0
    Behavior on opacity { NumberAnimation { duration: 500 } }
    NumberAnimation on t { from: 0; to: 1; duration: 1300 }
    Timer { id: least; interval: 2200; running: true }
    readonly property bool go: st.booted && !least.running
    onGoChanged: if (go) over = true

    Image {
        anchors.horizontalCenter: parent.horizontalCenter
        y: 360 + 26 * (1 - Math.min(1, s.t * 2.2))
        height: 190; width: height * 886 / 222
        source: "../assets/logo/logo-horizontal.png"; mipmap: true
        opacity: Math.min(1, s.t * 2.2)
    }
    Rectangle { anchors.horizontalCenter: parent.horizontalCenter; y: 626; height: 8; radius: 4; color: Theme.orange; width: 560 * Math.max(0, Math.min(1, (s.t - 0.45) / 0.55)) }
    Txt { anchors.horizontalCenter: parent.horizontalCenter; y: 676; text: "种子菌"; bold: true; font.pixelSize: 72; opacity: Math.max(0, Math.min(1, (s.t - 0.3) * 2.4)) }
    Txt { anchors.horizontalCenter: parent.horizontalCenter; y: 800; text: st.bootText; font.pixelSize: 34; color: Theme.grey }
    MouseArea { anchors.fill: parent }
}
