import QtQuick
import QtQuick.Effects
import "."

// 看成片：左边照片落下来，右边保存 / 再来一次 / 扫码带走
Item {
    id: r
    readonly property bool wall: st.page === "wall"
    visible: st.shot !== ""
    property bool big: false         // 放大到全屏，方便家长用手机拍下来
    onVisibleChanged: { big = false; if (visible) drop.restart() }
    Rectangle { anchors.fill: parent; color: "#d8e6f2fb" }
    Rectangle { anchors.fill: parent; color: "#90ffffff" }

    Item {
        id: card
        width: 1290
        height: im.status === Image.Ready ? width * im.sourceSize.height / im.sourceSize.width : 836
        x: 70; y: (1080 - height) / 2
        rotation: -1.6
        RectangularShadow { anchors.fill: im; blur: 60; offset.y: 20; radius: 6; color: "#500a3a5c" }
        Image { id: im; anchors.fill: parent; source: st.shot; cache: false; mipmap: true }
        ParallelAnimation {
            id: drop
            NumberAnimation { target: card; property: "scale"; from: 1.25; to: 1; duration: 420; easing.type: Easing.OutBack }
            NumberAnimation { target: card; property: "opacity"; from: 0; to: 1; duration: 200 }
            NumberAnimation { target: card; property: "rotation"; from: 5; to: -1.6; duration: 420; easing.type: Easing.OutBack }
        }
    }

    Column {
        x: 1430; width: 440
        anchors.verticalCenter: parent.verticalCenter
        spacing: 30
        Mascot { anchors.horizontalCenter: parent.horizontalCenter; height: 330; mood: "laugh"; visible: !r.wall }
        Btn { width: 440; visible: !r.wall; kind: st.saved ? "white" : "primary"; icon: st.saved ? "check" : "heart"; text: st.saved ? "已保存" : "保存作品"; onClicked: booth.save() }
        Btn { width: 440; icon: "zoom"; text: "放大，手机拍走"; size: 38; onClicked: r.big = true }
        Row {
            spacing: 20
            Btn { width: 210; icon: "qr"; text: "扫码"; size: 34; onClicked: booth.shareShot() }
            Btn { width: 210; visible: !r.wall; icon: "redo"; text: "重来"; size: 34; onClicked: booth.again() }
            Btn { width: 210; visible: r.wall; icon: "trash"; text: "删除"; size: 34; onClicked: booth.askDelete() }
        }
        Btn { width: 440; icon: r.wall ? "back" : "home"; text: r.wall ? "回作品墙" : "回主页"; onClicked: r.wall ? booth.again() : booth.home() }
    }

    Rectangle {
        visible: r.big
        anchors.fill: parent; color: "#ffffff"
        Image { anchors.centerIn: parent; height: 1080; width: Math.min(1920, height * im.sourceSize.width / Math.max(1, im.sourceSize.height)); fillMode: Image.PreserveAspectFit; source: r.big ? st.shot : ""; cache: false; mipmap: true }
        MouseArea { anchors.fill: parent; onClicked: r.big = false }
        Btn { x: 1788; y: 20; icon: "close"; onClicked: r.big = false }
    }
}
