import QtQuick
import QtQuick.Effects
import "."

// 变身魔镜 和 魔法照相馆：实时画面在最底层（Main.qml 里的 LiveView），这里只放按钮
Item {
    id: b
    readonly property bool studio: st.page === "studio"
    readonly property bool ai: studio && st.tab === "ai"
    readonly property bool free: st.shot === "" && st.busy === "" && st.ask === ""
    visible: free

    TopBar {
        title: b.studio ? "魔法照相馆" : "变身魔镜"
        hint: st.tip !== "" ? st.tip : b.ai ? "大人孩子一起拍也行" : b.studio ? "把脸变进场景里" : "张开嘴巴试试"
    }
    // 现场变 / AI 画
    Rectangle {
        visible: b.studio
        x: 960 - width / 2 + 170; y: 28; width: 520; height: 112; radius: 56; color: "#ffffff"
        Repeater {
            model: [{ id: "live", name: "现场变" }, { id: "ai", name: "AI 画" }]
            Rectangle {
                required property var modelData
                required property int index
                x: 10 + index * 250; y: 10; width: 250; height: 92; radius: 46
                color: st.tab === modelData.id ? Theme.blue : "transparent"
                Txt { anchors.centerIn: parent; text: modelData.name; bold: true; font.pixelSize: 40; color: st.tab === modelData.id ? "#ffffff" : Theme.grey }
                MouseArea { anchors.fill: parent; onClicked: booth.setTab(modelData.id) }
            }
        }
    }

    // 拍照
    Column {
        anchors.right: parent.right; anchors.rightMargin: 56
        y: 400
        spacing: 18
        Shutter { enabled: st.count === 0; visible: !b.ai || st.aiPhotos; onClicked: booth.shoot() }
        Rectangle {
            anchors.horizontalCenter: parent.horizontalCenter
            visible: !b.ai || st.aiPhotos
            width: 190; height: 60; radius: 30; color: "#a016121f"
            Txt { anchors.centerIn: parent; text: "比耶也能拍"; color: "#ffffff"; font.pixelSize: 30 }
        }
    }

    // 老师还没打开 AI 画
    Panel {
        visible: b.ai && !st.aiPhotos
        x: 460; y: 250; width: 1000; height: 460
        Icon { x: 70; y: 70; width: 130; height: 130; name: "lock"; color: Theme.blue }
        Txt { x: 250; y: 70; text: "AI 画还没有打开"; bold: true; font.pixelSize: 56 }
        Txt {
            x: 250; y: 160; width: 690; wrapMode: Text.Wrap; lineHeight: 1.25; color: Theme.grey; font.pixelSize: 36
            text: "它会把照片发到阿里云，请云端的画家来画。需要老师先在设置里打开。"
        }
        Btn { x: 250; y: 310; kind: "blue"; text: "请老师来打开"; onClicked: st.gate = "ai" }
    }

    // 底部：贴纸 / 场景 / 主题
    Rectangle {
        id: strip
        readonly property var items: b.ai ? st.themes : b.studio ? st.scenes : st.stickers
        visible: !b.ai || st.aiPhotos
        anchors.horizontalCenter: parent.horizontalCenter
        y: 826; height: 226; radius: 60
        width: row.width + 60
        color: "#eaffffff"
        Row {
            id: row
            anchors.centerIn: parent
            spacing: 14
            Repeater {
                model: strip.items
                Item {
                    id: cell
                    required property var modelData
                    required property int index
                    readonly property bool sel: st.pick === index
                    width: b.studio ? 226 : 190; height: 198
                    scale: sel ? 1.06 : 1
                    Behavior on scale { NumberAnimation { duration: 160; easing.type: Easing.OutBack } }
                    Rectangle {
                        anchors.horizontalCenter: parent.horizontalCenter
                        width: b.studio ? 214 : 146; height: 146; radius: b.studio ? 34 : 73
                        color: b.studio ? "#ffffff" : Theme.sky
                        border.color: cell.sel ? Theme.blue : "transparent"; border.width: 8
                    }
                    Photo {
                        visible: b.studio
                        x: (parent.width - width) / 2; y: 10; width: 194; height: 126; radius: 24
                        edge: 1; frame: cell.sel ? Theme.blue : "#ffffff"
                        source: !b.studio ? "" : b.ai ? "../assets/themes/" + cell.modelData.id + ".jpg" : "../assets/scenes/" + (cell.modelData.id === "seed" ? "seed_thumb" : cell.modelData.id) + ".jpg"
                    }
                    Image {
                        visible: !b.studio
                        anchors.horizontalCenter: parent.horizontalCenter
                        y: 15; width: 116; height: 116; fillMode: Image.PreserveAspectFit
                        source: b.studio ? "" : "../assets/stickers/t_" + cell.modelData.id + ".png"
                        mipmap: true
                    }
                    Txt { anchors.horizontalCenter: parent.horizontalCenter; y: 154; text: cell.modelData.name; font.pixelSize: 31; bold: cell.sel; color: cell.sel ? Theme.blue : Theme.ink }
                    MouseArea { anchors.fill: parent; onClicked: booth.pick(cell.index) }
                }
            }
            // 自己说一个
            Item {
                visible: b.ai
                width: 226; height: 198
                Rectangle {
                    x: 6; width: 214; height: 146; radius: 34
                    color: say.pressed || st.pick === st.themes.length ? Theme.blue : Theme.sky
                    Icon { anchors.centerIn: parent; width: 78; height: 78; name: "mic"; color: say.pressed || st.pick === st.themes.length ? "#ffffff" : Theme.blue }
                    MouseArea { id: say; anchors.fill: parent; onPressed: core.pttDown(); onReleased: core.pttUp(); onCanceled: core.pttUp() }
                }
                Txt { anchors.horizontalCenter: parent.horizontalCenter; y: 154; text: st.phase === "listening" ? "我在听…" : "按住自己说"; font.pixelSize: 31 }
            }
        }
    }
    Rectangle { // 自己说的场景
        visible: st.custom !== "" && b.ai
        x: 260; y: 710; width: 1300; height: 96; radius: 48; color: "#e6ffffff"
        Txt { anchors.fill: parent; anchors.leftMargin: 44; anchors.rightMargin: 44; verticalAlignment: Text.AlignVCenter; horizontalAlignment: Text.AlignHCenter; text: st.custom; font.pixelSize: 32; elide: Text.ElideRight }
    }
}
