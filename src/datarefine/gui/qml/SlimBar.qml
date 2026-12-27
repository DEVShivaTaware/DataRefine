import QtQuick
import QtQuick.Controls.Basic
ScrollBar {
    implicitWidth: 7; implicitHeight: 7
    padding: 1
    background: Item {}
    contentItem: Rectangle {
        implicitWidth: 5; implicitHeight: 5
        radius: 3
        color: parent.active ? theme.focus : theme.border
    }
}
