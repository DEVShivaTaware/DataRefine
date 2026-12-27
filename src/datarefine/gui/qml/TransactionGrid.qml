import QtQuick
import QtQuick.Controls

Panel {
    id: grid
    property var widths: [108, 112, 255, 76, 157, 155, 184, 156, 245, 124, 300]
    function span(i) {
        return view.hidden.includes(i) ? 0 : widths[i];
    }
    function home() {
        rows.currentIndex = -1;
        rows.positionViewAtBeginning();
    }
    Flickable {
        id: pane
        anchors.fill: parent
        anchors.margins: 5
        clip: true
        flickableDirection: Flickable.HorizontalFlick
        boundsBehavior: Flickable.StopAtBounds
        contentWidth: Math.max(width, grid.widths.reduce((n, w, i) => n + grid.span(i), 0))
        ScrollBar.horizontal: SlimBar {}
        Row {
            id: header
            height: 40
            Repeater {
                model: view.labels
                Item {
                    id: head
                    required property int index
                    required property string modelData
                    width: grid.span(index)
                    height: 40
                    visible: width > 0
                    Choice {
                        anchors.fill: parent
                        anchors.rightMargin: 5
                        text: head.modelData + (view.sortKey === head.index ? (view.descending ? " ↓" : " ↑") : "")
                        checked: view.sortKey === head.index
                        enabled: head.index < 10
                        onClicked: {
                            view.descending = view.sortKey === head.index ? !view.descending : false;
                            view.sortKey = head.index;
                            view.reload(0);
                        }
                    }
                    Rectangle {
                        anchors.right: parent.right
                        width: 1
                        height: 22
                        y: 9
                        color: theme.border
                    }
                    MouseArea {
                        width: 9
                        x: parent.width - 6
                        height: 40
                        cursorShape: Qt.SplitHCursor
                        property real origin
                        onPressed: mouse => origin = mapToItem(grid, mouse.x, 0).x - head.width
                        onPositionChanged: mouse => {
                            if (!pressed)
                                return;
                            let sizes = grid.widths.slice();
                            sizes[head.index] = Math.max(74, Math.min(650, mapToItem(grid, mouse.x, 0).x - origin));
                            grid.widths = sizes;
                        }
                    }
                }
            }
        }
        ListView {
            id: rows
            Accessible.name: "Retail transactions"
            y: 43
            height: parent.height - 56
            width: pane.contentWidth
            clip: true
            model: view.batch.rows
            reuseItems: true
            activeFocusOnTab: true
            boundsBehavior: Flickable.StopAtBounds
            Keys.onReturnPressed: if (currentIndex >= 0)
                view.selected = model[currentIndex]
            Keys.onSpacePressed: if (currentIndex >= 0)
                view.selected = model[currentIndex]
            ScrollBar.vertical: SlimBar {
                parent: grid
                x: grid.width - 8
                y: 50
                height: rows.height
            }
            delegate: Rectangle {
                id: line
                required property int index
                required property var modelData
                width: rows.width
                height: 42
                Accessible.role: Accessible.ListItem
                Accessible.name: modelData.cells.slice(0, 9).join(" ")
                Accessible.selected: ListView.isCurrentItem
                color: ListView.isCurrentItem ? theme.selected : over.hovered ? theme.surface : index % 2 ? theme.card : theme.sidebar
                Behavior on color {
                    ColorAnimation {
                        duration: theme.hover
                    }
                }
                HoverHandler {
                    id: over
                }
                TapHandler {
                    onTapped: {
                        rows.currentIndex = line.index;
                        rows.forceActiveFocus();
                        view.selected = line.modelData;
                    }
                }
                Row {
                    Repeater {
                        model: view.labels.length
                        Item {
                            required property int index
                            width: grid.span(index)
                            height: line.height
                            visible: width > 0
                            Heading {
                                id: cell
                                anchors.fill: parent
                                anchors.margins: 9
                                verticalAlignment: Text.AlignVCenter
                                horizontalAlignment: index >= 3 && index <= 5 ? Text.AlignRight : Text.AlignLeft
                                font.pixelSize: 13
                                font.weight: index === 0 || index === 5 ? Font.DemiBold : Font.Normal
                                color: index === 0 ? theme.secondary : index === 5 && Number(line.modelData.cells[index]) < 0 ? theme.error : index === 10 ? theme.warning : theme.ink
                                text: index === 10 ? (view.flags(line.modelData) || "—") : ((index === 4 || index === 5) && line.modelData.cells[index] ? win.sterling(line.modelData.cells[index]) : line.modelData.cells[index] || "—")
                                HoverHandler {
                                    id: hover
                                }
                                ToolTip.visible: hover.hovered && (cell.truncated || index === 2)
                                ToolTip.delay: 400
                                ToolTip.text: cell.text.replace(/&/g, "&amp;").replace(/</g, "&lt;")
                            }
                        }
                    }
                }
            }
        }
    }
}
