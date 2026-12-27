import QtQuick
import QtQuick.Controls

Panel {
    id: grid
    height: lines.height + 12
    // Keep a bounded pool across filters, route changes and snapshot swaps.
    readonly property var headers: page.modelView?.headers || []
    readonly property var cells: page.modelView?.cells || []
    readonly property int capacity: page.snapshot?.columnCapacity || 0
    readonly property real cellWidth: lines.width / Math.max(1, headers.length)
    Column {
        id: lines
        x: 6
        y: 6
        width: parent.width - 12
        Row {
            width: parent.width
            Repeater {
                model: grid.capacity
                Choice {
                    required property int index
                    visible: index < grid.headers.length
                    width: grid.cellWidth
                    text: (grid.headers[index] || "") + (page.sortKey === index ? (page.descending ? " ↓" : " ↑") : "")
                    onClicked: {
                        page.descending = page.sortKey === index ? !page.descending : index !== 0;
                        page.sortKey = index;
                        page.offset = 0;
                        page.applyView(false);
                    }
                }
            }
        }
        Repeater {
            model: page.modelView?.pageSize || 0
            AbstractButton {
                id: line
                objectName: "aggregateRow" + index
                required property int index
                readonly property var values: grid.cells[index] || []
                visible: index < grid.cells.length
                width: lines.width
                height: 38
                hoverEnabled: true
                Accessible.name: values.join(" ")
                onClicked: {
                    page.selected = page.selected === index ? -1 : index;
                    if (page.selected >= 0)
                        scroll.contentY = Math.max(0, grid.y - summary.parent.height - 60);
                }
                background: Rectangle {
                    color: line.index === page.selected ? theme.selected : line.hovered ? theme.surface : line.index % 2 ? theme.sidebar : "transparent"
                    radius: 6
                    border.color: line.visualFocus ? theme.focus : "transparent"
                    Behavior on color {
                        ColorAnimation {
                            duration: theme.hover
                        }
                    }
                }
                contentItem: Row {
                    Repeater {
                        model: grid.capacity
                        Heading {
                            required property int index
                            readonly property string cell: line.values[index] || ""
                            visible: index < line.values.length
                            width: grid.cellWidth
                            height: 38
                            leftPadding: 7
                            rightPadding: 7
                            font.pixelSize: page.compact ? 11 : 13
                            color: index === 0 ? theme.secondary : cell.startsWith("-") ? theme.error : theme.ink
                            horizontalAlignment: index ? Text.AlignRight : Text.AlignLeft
                            verticalAlignment: Text.AlignVCenter
                            text: cell
                            HoverHandler {
                                id: mouse
                            }
                            ToolTip.visible: mouse.hovered && truncated
                            ToolTip.text: cell.replace(/&/g, "&amp;")
                        }
                    }
                }
            }
        }
    }
}
