import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
Item {
    property int route: win.page
    onRouteChanged: fade.restart()
    NumberAnimation { id: fade; target: parent; property: "opacity"; from: .25; to: 1; duration: theme.duration; easing.type: theme.curve }
}
