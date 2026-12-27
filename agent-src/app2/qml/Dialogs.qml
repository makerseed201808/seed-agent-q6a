import QtQuick
import "."

// 所有盖在最上面的提示：同意书、老师验证、扫码、聊天记录、放大看图
Item {
    id: d
    anchors.fill: parent

    component Veil: Rectangle {
        anchors.fill: parent; color: "#8816121f"
        MouseArea { anchors.fill: parent }
    }

    // ---------------- 问一问
    Item {
        id: askBox
        anchors.fill: parent
        visible: st.ask === "photo" || st.ask === "doodle" || st.ask === "delete" || st.ask === "quit" || st.ask === "clear"
        readonly property var words: ({
            photo: ["cloud", "把这张照片发给云端的画家？", "照片会发到阿里云，只用来画这一张画，\n种子菌不会保存原来的照片。小朋友请让家长来点。", "家长同意", "不发了"],
            doodle: ["cloud", "把这张图发给云端的画家？", "框里拍到的都会发到阿里云，照着画成插画，\n拍到的人也会画进去，小朋友请让家长来点。", "同意，开始画", "不发了"],
            "delete": ["trash", "要删掉这件作品吗？", "删掉以后就找不回来了。", "删掉", "留着"],
            clear: ["trash", "要清空作品墙吗？", "墙上的作品会全部删掉，找不回来。", "全部删掉", "留着"],
            quit: ["power", "要关掉种子菌吗？", "再点桌面上的图标，就能叫醒我。", "关掉", "继续玩"]
        })
        readonly property var w: words[st.ask] || ["", "", "", "", ""]
        Veil {}
        Panel {
            anchors.centerIn: parent
            width: 1180; height: 560
            Icon { x: 70; y: 74; width: 140; height: 140; name: askBox.w[0]; color: Theme.blue; weight: 1.8 }
            Txt { x: 260; y: 74; width: 860; text: askBox.w[1]; bold: true; font.pixelSize: 56 }
            Txt { x: 260; y: 170; width: 860; text: askBox.w[2]; font.pixelSize: 38; lineHeight: 1.35; color: Theme.grey }
            Row {
                anchors.horizontalCenter: parent.horizontalCenter
                y: 370; spacing: 40
                Btn { implicitWidth: 420; implicitHeight: 124; size: 44; text: askBox.w[4]; onClicked: booth.refuse() }
                Btn { implicitWidth: 460; implicitHeight: 124; size: 44; kind: "primary"; text: askBox.w[3]; onClicked: st.ask === "quit" ? core.quit() : booth.agree() }
            }
        }
    }

    // ---------------- 老师验证：算一道乘法
    Item {
        id: gate
        anchors.fill: parent
        visible: st.gate !== ""
        readonly property var why: ({
            ai: "打开后，每次点「家长同意」，照片就会发到阿里云画图。人脸属于敏感信息，请一定先征得家长同意。",
            settings: "正在摊位模式。算对了就能进入设置。", quit: "正在摊位模式。算对了就能关掉种子菌。"
        })
        function pass() {
            var g = st.gate
            st.gate = ""
            if (g === "ai") core.setAiPhotos(true)
            else if (g === "settings") booth.open("settings")
            else if (g === "quit") st.ask = "quit"
        }
        property int a: 13
        property int b: 7
        property string typed: ""
        onVisibleChanged: if (visible) { a = 12 + Math.floor(Math.random() * 8); b = 6 + Math.floor(Math.random() * 4); typed = "" }
        function key(k) {
            if (k === "删") { typed = typed.slice(0, -1); return }
            typed = (typed + k).slice(0, 3)
            if (typed.length === String(a * b).length) {
                if (Number(typed) === a * b) pass(); else { wrong.restart(); typed = "" }
            }
        }
        Veil {}
        Panel {
            id: gp
            anchors.centerIn: parent
            width: 1300; height: 720
            SequentialAnimation { id: wrong
                NumberAnimation { target: gp; property: "anchors.horizontalCenterOffset"; to: 24; duration: 60 }
                NumberAnimation { target: gp; property: "anchors.horizontalCenterOffset"; to: -24; duration: 90 }
                NumberAnimation { target: gp; property: "anchors.horizontalCenterOffset"; to: 0; duration: 60 } }
            Txt { x: 70; y: 64; text: "请老师来算一算"; bold: true; font.pixelSize: 54 }
            Txt { x: 70; y: 156; width: 560; wrapMode: Text.Wrap; lineHeight: 1.35; font.pixelSize: 34; color: Theme.grey
                text: gate.why[st.gate] || "" }
            Txt { x: 70; y: 420; text: gate.a + " × " + gate.b + " = " + (gate.typed || "?"); bold: true; font.pixelSize: 88; color: Theme.blue }
            Btn { x: 70; y: 566; text: "取消"; onClicked: st.gate = "" }
            Grid {
                x: 730; y: 60; columns: 3; spacing: 20
                Repeater {
                    model: ["1", "2", "3", "4", "5", "6", "7", "8", "9", "删", "0"]
                    Btn { required property var modelData; implicitWidth: 156; implicitHeight: 134; kind: "soft"; size: 56; text: modelData; onClicked: gate.key(modelData) }
                }
            }
        }
    }

    // ---------------- 扫码带走
    Item {
        anchors.fill: parent
        visible: st.qr !== ""
        Veil {}
        Panel {
            anchors.centerIn: parent
            width: 1240; height: 680
            Image { x: 60; y: 70; width: 540; height: 540; source: st.qr; cache: false; smooth: false }
            Txt { x: 660; y: 110; text: "扫一扫，带回家"; bold: true; font.pixelSize: 60 }
            Txt { x: 660; y: 216; width: 520; wrapMode: Text.Wrap; lineHeight: 1.4; font.pixelSize: 38; color: Theme.grey; text: "手机要先连上和种子菌\n一样的 WiFi。\n二维码 5 分钟后失效。" }
            Btn { x: 660; y: 480; implicitWidth: 420; kind: "blue"; icon: "check"; text: "好了"; onClicked: booth.closeShare() }
        }
    }

    // ---------------- 聊天记录
    Item {
        anchors.fill: parent
        visible: st.logOpen
        Veil {}
        Panel {
            anchors.centerIn: parent
            width: 1400; height: 960
            Txt { x: 60; y: 46; text: "聊天记录"; bold: true; font.pixelSize: 52 }
            Btn { x: 1240; y: 26; kind: "soft"; icon: "close"; onClicked: st.logOpen = false }
            ListView {
                x: 60; y: 160; width: 1280; height: 760
                clip: true; spacing: 26
                model: st.log
                onVisibleChanged: positionViewAtEnd()
                delegate: Item {
                    required property var modelData
                    readonly property bool me: modelData.who === "user"
                    width: 1280; height: say.height
                    Rectangle {
                        id: say
                        width: Math.min(1000, line.implicitWidth + 68); height: line.height + 48; radius: 38
                        x: me ? 1280 - width : 0
                        color: me ? Theme.blue : Theme.sky
                        Txt { id: line; x: 34; y: 24; width: Math.min(implicitWidth, 932); wrapMode: Text.Wrap; lineHeight: 1.2; text: modelData.text; font.pixelSize: 36; color: me ? "#ffffff" : Theme.ink }
                    }
                }
            }
            Txt { anchors.centerIn: parent; visible: st.log.length === 0; text: "还没有聊过天呢"; font.pixelSize: 40; color: Theme.grey }
        }
    }

    // ---------------- 放大看图
    Item {
        anchors.fill: parent
        visible: st.zoom !== ""
        Veil {}
        Image { anchors.centerIn: parent; width: 1400; height: 788; source: st.zoom; cache: false; fillMode: Image.PreserveAspectFit; mipmap: true }
        Row {
            anchors.horizontalCenter: parent.horizontalCenter; y: 940; spacing: 40
            Btn { icon: "close"; text: "关闭"; onClicked: st.zoom = "" }
            Btn { kind: "primary"; icon: "heart"; text: "保存作品"; onClicked: { booth.savePicture(); st.zoom = "" } }
        }
    }
}
