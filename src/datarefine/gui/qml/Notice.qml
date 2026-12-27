import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
Panel {
    Accessible.role:Accessible.StaticText
    Accessible.name:title+". "+detail
    property string title
    property string detail
    Column {
        anchors.centerIn: parent; spacing: 12
        Heading { anchors.horizontalCenter: parent.horizontalCenter; text: parent.parent.title }
        Heading { anchors.horizontalCenter: parent.horizontalCenter; text: parent.parent.detail; color: theme.muted; font.pixelSize: 13 }
    }
}
