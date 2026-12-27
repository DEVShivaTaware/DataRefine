import QtQuick
import QtQuick.Controls

TextField {
    id: field
    implicitHeight: 36
    verticalAlignment: TextInput.AlignVCenter
    topPadding: 0
    bottomPadding: 0
    leftPadding: 12
    rightPadding: 10
    color: theme.ink
    placeholderTextColor: theme.muted
    font.pixelSize: 13
    maximumLength: 96
    selectByMouse: true
    Accessible.name: placeholderText
    background: Rectangle {
        radius: 8
        color: theme.sidebar
        border.width: field.activeFocus ? theme.outline : 1
        border.color: field.activeFocus ? theme.focus : theme.border
    }
}
