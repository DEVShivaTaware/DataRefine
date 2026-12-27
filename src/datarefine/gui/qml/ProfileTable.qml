import QtQuick
import QtQuick.Controls

Panel {
    id: table
    required property var headers
    required property var contentRows
    property bool selectable: false
    height: lines.height + 12
    Column {
        id: lines
        x: 6
        y: 6
        width: parent.width - 12
        Repeater {
            model: [table.headers].concat(table.contentRows)
            AbstractButton {
                id: record
                required property int index
                required property var modelData
                width: lines.width
                height: 34
                enabled: index > 0 && table.selectable
                hoverEnabled: enabled
                Accessible.name: modelData.join(" ")
                onClicked: page.column = index - 1
                background: Rectangle {
                    color: table.selectable && record.index === page.column + 1 ? theme.selected : record.hovered ? theme.surface : record.index % 2 ? theme.sidebar : "transparent"
                    radius: 6
                    border.color: record.visualFocus ? theme.focus : "transparent"
                    Behavior on color {
                        ColorAnimation {
                            duration: theme.hover
                        }
                    }
                }
                contentItem: Row {
                    Repeater {
                        model: table.headers.length
                        Heading {
                            required property int index
                            width: lines.width / table.headers.length
                            height: 34
                            leftPadding: 7
                            verticalAlignment: Text.AlignVCenter
                            font.pixelSize: page.compact ? 11 : 13
                            color: record.index === 0 ? theme.muted : index === 0 ? theme.secondary : theme.ink
                            text: record.modelData[index]
                            HoverHandler {
                                id: hover
                            }
                            ToolTip.visible: hover.hovered && truncated
                            ToolTip.text: text
                        }
                    }
                }
            }
        }
    }
}
