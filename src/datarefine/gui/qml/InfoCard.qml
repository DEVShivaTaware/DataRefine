import QtQuick
import QtQuick.Layouts

Panel {
    id: info
    required property string title
    property string detail: ""
    property color accent: theme.ink
    implicitHeight: body.implicitHeight + 30
    ColumnLayout {
        id: body
        anchors {
            left: parent.left
            right: parent.right
            top: parent.top
            margins: 15
        }
        spacing: 6
        Heading {
            Layout.fillWidth: true
            text: info.title
            color: info.accent
            font.pixelSize: 16
            wrapMode: Text.Wrap
        }
        Heading {
            Layout.fillWidth: true
            visible: text.length > 0
            text: info.detail
            wrapMode: Text.Wrap
            color: theme.muted
            font.weight: Font.Normal
            font.pixelSize: 14
            lineHeight: 1.25
        }
    }
}
