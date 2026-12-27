import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
Grid {
    columns: 2; spacing: theme.gap
    Repeater { model: 6; Panel { width: (parent.width-theme.gap)/2; height: 104 } }
    SequentialAnimation on opacity {
        running: visible && !theme.reduced; loops: Animation.Infinite
        NumberAnimation { to: .45; duration: 640 }
        NumberAnimation { to: 1; duration: 640 }
    }
}
