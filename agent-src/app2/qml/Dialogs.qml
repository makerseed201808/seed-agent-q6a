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

    // ---------------- 扫码带走：先连上种子菌的 WiFi，再打开照片
    component Code: Item {                  // 一步一张卡片。没轮到的那张不露出二维码，免得手机扫错
        id: k
        property int no
        property string title
        property string image
        property string icon
        property string cover               // 没轮到时，盖在上面的字
        property string note
        property string small
        property bool on
        property bool ok
        signal picked
        width: 690; height: 656
        Rectangle { anchors.fill: parent; radius: 36; color: k.on ? Theme.sky : "#f5f8fa"; border.width: k.on ? 5 : 0; border.color: Theme.blue }
        Rectangle {
            x: 40; y: 32; width: 68; height: 68; radius: 34
            color: k.ok ? Theme.green : k.on ? Theme.blue : "#b8c6d2"
            Txt { visible: !k.ok; anchors.centerIn: parent; text: k.no; bold: true; color: "#ffffff"; font.pixelSize: 42 }
            Icon { visible: k.ok; anchors.centerIn: parent; width: 48; height: 48; name: "check"; color: "#ffffff"; weight: 3 }
        }
        Txt { x: 130; y: 34; text: k.title; bold: true; font.pixelSize: 46; color: k.on || k.ok ? Theme.ink : Theme.grey }
        Rectangle {
            anchors.horizontalCenter: parent.horizontalCenter
            y: 114; width: 424; height: 424; radius: 24; color: "#ffffff"
            Image { visible: k.on; anchors.centerIn: parent; width: 412; height: 412; source: k.image; cache: false; smooth: false }
            Icon { visible: !k.on; anchors.horizontalCenter: parent.horizontalCenter; y: 92; width: 130; height: 130; name: k.icon; color: k.ok ? Theme.green : "#b8c6d2"; weight: 1.8 }
            Txt { visible: !k.on; anchors.horizontalCenter: parent.horizontalCenter; y: 254; horizontalAlignment: Text.AlignHCenter; lineHeight: 1.2; text: k.cover; color: Theme.grey; font.pixelSize: 32 }
            Icon {                              // 热点还没打开：转圈
                visible: k.on && k.image === ""; anchors.centerIn: parent; width: 110; height: 110; name: "redo"; color: Theme.blue; weight: 1.8
                RotationAnimation on rotation { running: k.visible && k.image === ""; from: 0; to: 360; duration: 1100; loops: Animation.Infinite }
            }
        }
        Txt { anchors.horizontalCenter: parent.horizontalCenter; y: 542; text: k.note; bold: true; font.pixelSize: 38; color: k.on || k.ok ? Theme.ink : Theme.grey }
        Txt { anchors.horizontalCenter: parent.horizontalCenter; y: 594; text: k.small; font.pixelSize: 32; color: Theme.grey }
        MouseArea { anchors.fill: parent; enabled: !k.on; onClicked: k.picked() }
    }
    Item {
        id: scan
        anchors.fill: parent
        visible: st.share !== ""
        readonly property bool lan: st.share === "lan" || st.share === "done" && st.qrWifi === ""   // 没有热点，手机和板子连同一个 WiFi
        readonly property bool got: st.share === "done"
        property int turned: 0              // 用手点开的那一张；0 = 跟着手机的进度走
        readonly property int step: turned > 0 ? turned : st.share === "opening" || st.share === "join" ? 1 : 2
        onVisibleChanged: turned = 0
        Connections { target: st; function onValueChanged(key, value) { if (key === "phones" || key === "share") scan.turned = 0 } }
        Veil {}
        Panel {
            visible: !scan.lan
            anchors.centerIn: parent
            width: 1520; height: 980
            Txt { x: 60; y: 42; text: scan.got ? "照片打开啦！" : "扫两次，照片带回家"; bold: true; font.pixelSize: 58 }
            Txt { anchors.right: parent.right; anchors.rightMargin: 60; y: 62; text: "二维码 5 分钟后失效"; font.pixelSize: 32; color: Theme.grey }
            Code {
                x: 60; y: 146; no: 1; title: "先连上我的 WiFi"; image: st.qrWifi; icon: "wifi"; on: scan.step === 1; ok: st.phones > 0
                cover: "手机已经连上了\n换一台手机，点这里"
                note: st.wifiName || "正在打开 WiFi…"; small: st.wifiPass ? "密码 " + st.wifiPass : ""
                onPicked: scan.turned = 1
            }
            Code {
                x: 770; y: 146; no: 2; title: "再打开照片"; image: st.qr; icon: "qr"; on: scan.step === 2; ok: scan.got
                cover: "连上 WiFi 以后\n再扫这一个"
                note: scan.got ? "长按照片，就能保存" : on ? "扫这个码，打开照片" : "手机连上以后再扫"; small: scan.got ? "存好了就点「好了」，手机恢复上网" : ""
                onPicked: if (st.share !== "opening") scan.turned = 2
            }
            Txt { x: 60; y: 824; width: 1020; wrapMode: Text.Wrap; lineHeight: 1.25; font.pixelSize: 34; color: Theme.grey
                text: "请用手机的相机扫，不要用微信扫。\n手机说“不能上网”，就选继续使用；照片打不开，就先关掉流量。" }
            Btn { x: 1140; y: 836; implicitWidth: 320; kind: "blue"; icon: "check"; text: "好了"; onClicked: booth.closeShare() }
        }
        Panel {
            visible: scan.lan
            anchors.centerIn: parent
            width: 1300; height: 680
            Image { x: 60; y: 70; width: 540; height: 540; source: st.qr; cache: false; smooth: false }
            Txt { x: 660; y: 84; text: scan.got ? "照片打开啦！" : "扫一扫，带回家"; bold: true; font.pixelSize: 60 }
            Txt { x: 660; y: 186; width: 580; wrapMode: Text.Wrap; lineHeight: 1.3; font.pixelSize: 38; color: Theme.grey
                text: scan.got ? "长按照片，就能保存。" : "手机要先连上这个 WiFi：\n" + (st.wifiName || "和种子菌一样的 WiFi") + "\n用流量打不开。\n二维码 5 分钟后失效。" }
            Btn { x: 660; y: 506; implicitWidth: 420; kind: "blue"; icon: "check"; text: "好了"; onClicked: booth.closeShare() }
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
