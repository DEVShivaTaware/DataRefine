import QtQuick
Rectangle {
    radius: theme.radius
    color: theme.card
    border.color: theme.border
    Rectangle { z: -1; width: parent.width; height: parent.height; y: 3; radius: parent.radius; color: theme.shadow }
}
