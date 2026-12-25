import QtQuick
import "."

Text {
    property bool bold: false
    font.family: Theme.font
    font.pixelSize: 36
    font.weight: bold ? Font.Black : Font.Medium
    color: Theme.ink
    textFormat: Text.PlainText
}
