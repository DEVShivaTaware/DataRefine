import QtQuick
import QtQuick.Controls

AbstractButton {
    id: btn
    Accessible.name: text
    Keys.onReturnPressed: click()
    Keys.onEnterPressed: click()
    property bool primary: false
    implicitHeight: 34
    implicitWidth: label.implicitWidth + 24
    hoverEnabled: true
    opacity: enabled ? 1 : 0.45
    background: Rectangle {
        radius: 8
        color: btn.primary ? (btn.hovered ? "#6265E9" : "#4F50CC") : btn.checked || btn.hovered ? theme.selected : theme.card
        border.width:btn.activeFocus ? theme.outline : 1
        border.color: btn.activeFocus ? theme.focus : btn.checked ? theme.primary : theme.border
        Behavior on color {
            ColorAnimation {
                duration: theme.hover
            }
        }
    }
    contentItem: Heading {
        id: label
        text: btn.text
        color:btn.primary?'white':theme.ink
        font.pixelSize: 13
        horizontalAlignment: Text.AlignHCenter
        verticalAlignment: Text.AlignVCenter
    }
}
