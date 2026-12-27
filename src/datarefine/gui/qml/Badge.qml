import QtQuick
Rectangle {
    Accessible.name:label
    Accessible.role: Accessible.StaticText
    property string label
    property color tone: theme.success
    implicitWidth: caption.width + 34
    implicitHeight: 28
    color: Qt.alpha(tone, .12)
    radius: 14
    Rectangle { x: 11; y: 11; width: 6; height: 6; radius: 3; color: parent.tone }
    Heading { id: caption; x: 23; anchors.verticalCenter: parent.verticalCenter; text: parent.label; font.pixelSize: theme.small; color: theme.light ? parent.tone : Qt.tint(parent.tone,"#55ffffff") }
}
