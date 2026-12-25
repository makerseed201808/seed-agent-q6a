import QtQuick
import QtQuick.Window
import QtQuick.Effects
import Seed 1.0
import "."

Window {
    id: win
    width: 1920; height: 1080
    visible: true
    visibility: st.windowed ? Window.Windowed : Window.FullScreen
    color: Theme.sky
    title: "种子菌"
    // 截图用异步的 grabToImage。不要在 Python 里调用 grabWindow()：它会拿着锁等画面线程，画面线程又在等锁，整个程序就卡死了
    property string grabTo: ""
    readonly property bool bye: st.closing
    onByeChanged: if (bye) Qt.callLater(win.close)
    onGrabToChanged: if (grabTo !== "") stage.grabToImage(function (r) { r.saveToFile(win.grabTo); win.grabTo = "" })

    // 所有页面都按 1920x1080 排版，再整体缩放到屏幕大小
    Item {
        id: stage
        width: 1920; height: 1080
        scale: Math.min(win.width / 1920, win.height / 1080)
        transformOrigin: Item.TopLeft
        x: (win.width - 1920 * scale) / 2
        y: (win.height - 1080 * scale) / 2
        clip: true
        readonly property bool live: ["mirror", "studio", "faces"].indexOf(st.page) >= 0 || st.page === "comic" && st.stage === "shoot" || st.page === "doodle" && st.stage === "aim"

        Image { anchors.fill: parent; source: "../assets/home.jpg"; visible: !stage.live }
        LiveView { anchors.fill: parent; visible: stage.live; smooth: true }

        component Page: Loader {
            property string name
            property string also: "-"
            readonly property bool on: st.page === name || st.page === also
            anchors.fill: parent
            active: on || item !== null
            visible: on
        }
        Page { name: "home"; source: "Home.qml" }
        Page { name: "mirror"; also: "studio"; source: "Booth.qml" }
        Page { name: "faces"; source: "Faces.qml" }
        Page { name: "comic"; source: "Comic.qml" }
        Page { name: "doodle"; source: "Doodle.qml" }
        Page { name: "wall"; source: "Wall.qml" }
        Page { name: "settings"; source: "Settings.qml" }

        // 正在忙（AI 画图、编故事）
        Item {
            anchors.fill: parent
            visible: st.busy !== ""
            Rectangle { anchors.fill: parent; color: "#d0e6f2fb" }
            MouseArea { anchors.fill: parent }
            Mascot { anchors.horizontalCenter: parent.horizontalCenter; y: 150; height: 560; mood: "curious"; phase: "thinking" }
            Txt { anchors.horizontalCenter: parent.horizontalCenter; y: 750; text: st.busy; bold: true; font.pixelSize: 60 }
            Rectangle {
                id: track
                anchors.horizontalCenter: parent.horizontalCenter
                y: 860; width: 720; height: 26; radius: 13; color: "#ffffff"; clip: true
                Rectangle {
                    width: 240; height: 26; radius: 13; color: Theme.blue
                    SequentialAnimation on x {
                        running: st.busy !== ""; loops: Animation.Infinite
                        NumberAnimation { from: 0; to: 480; duration: 1100; easing.type: Easing.InOutSine }
                        NumberAnimation { from: 480; to: 0; duration: 1100; easing.type: Easing.InOutSine }
                    }
                }
            }
            Btn { anchors.horizontalCenter: parent.horizontalCenter; y: 930; text: "不等了"; onClicked: booth.again() }
        }

        Loader { anchors.fill: parent; active: st.shot !== "" || item !== null; source: "Review.qml" }

        // 出错提示
        Rectangle {
            visible: st.error !== "" && st.error !== "locked" && st.shot === ""
            anchors.horizontalCenter: parent.horizontalCenter
            y: 200; width: err.width + 90; height: 104; radius: 52; color: Theme.ink
            Txt { id: err; anchors.centerIn: parent; text: st.error; color: "#ffffff"; font.pixelSize: 38 }
            MouseArea { anchors.fill: parent; onClicked: st.error = "" }
        }

        // 倒数 3 2 1
        Txt {
            id: big
            anchors.centerIn: parent
            visible: st.count > 0
            text: st.count
            bold: true; font.pixelSize: 460; color: "#ffffff"
            style: Text.Outline; styleColor: Theme.blue
            onTextChanged: if (st.count > 0) grow.restart()
            NumberAnimation { id: grow; target: big; property: "scale"; from: 1.5; to: 0.9; duration: 700; easing.type: Easing.OutCubic }
        }

        // 闪光
        Rectangle {
            id: flash
            anchors.fill: parent; color: "#ffffff"; opacity: 0; visible: opacity > 0
            property int n: st.flash
            onNChanged: if (n > 0) boom.restart()
            NumberAnimation { id: boom; target: flash; property: "opacity"; from: 1; to: 0; duration: 480; easing.type: Easing.OutQuad }
        }

        Dialogs {}

        // 小提示条
        Rectangle {
            id: tip
            property int n: st.toastTick
            onNChanged: if (n > 0) show.restart()
            anchors.horizontalCenter: parent.horizontalCenter
            y: 160; width: tipText.width + 90; height: 100; radius: 50; color: "#ee16121f"
            opacity: 0; visible: opacity > 0
            Txt { id: tipText; anchors.centerIn: parent; text: st.toast; color: "#ffffff"; font.pixelSize: 36 }
            SequentialAnimation {
                id: show
                NumberAnimation { target: tip; property: "opacity"; to: 1; duration: 160 }
                PauseAnimation { duration: 2200 }
                NumberAnimation { target: tip; property: "opacity"; to: 0; duration: 300 }
            }
        }
        Splash {}
    }
}
