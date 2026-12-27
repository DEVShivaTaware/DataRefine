import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ColumnLayout {
    id: diagram
    property real zoom: 1
    property var points: [[624, 8], [320, 8], [16, 8], [320, 245], [624, 245]]
    function pos(name) {
        return points[db.tables.findIndex(t => t.name === name)];
    }
    function active(e) {
        return [e.child, e.parent].includes(db.item.name);
    }
    RowLayout {
        Choice {
            text: "−"
            onClicked: zoom = Math.max(.55, zoom - .1)
        }
        Choice {
            text: "+"
            onClicked: zoom = Math.min(1.8, zoom + .1)
        }
        Choice {
            text: "Reset"
            onClicked: {
                zoom = 1;
                pan.contentX = 0;
                pan.contentY = 0;
            }
        }
        Choice {
            text: "Inspect " + db.item.name
            onClicked: db.tab = 1
        }
        Heading {
            Layout.fillWidth: true
            text: "Drag to pan"
            font.pixelSize: 12
            color: theme.muted
        }
    }
    Flickable {
        id: pan
        clip: true
        Layout.fillWidth: true
        Layout.fillHeight: true
        contentWidth: 905 * zoom
        contentHeight: 454 * zoom
        ScrollBar.horizontal: SlimBar {}
        ScrollBar.vertical: SlimBar {}
        Item {
            width: 905
            height: 454
            scale: zoom
            transformOrigin: Item.TopLeft
            Canvas {
                id: lines
                anchors.fill: parent
                property int selection: db.table
                onSelectionChanged: requestPaint()
                onPaint: {
                    let ctx = getContext("2d");
                    ctx.clearRect(0, 0, width, height);
                    for (let e of db.info.edges) {
                        let a = diagram.pos(e.child), b = diagram.pos(e.parent);
                        ctx.strokeStyle = diagram.active(e) ? "#22D3EE" : "#7385A8";
                        ctx.lineWidth = diagram.active(e) ? 3 : 1.5;
                        ctx.beginPath();
                        ctx.moveTo(a[0] + 132, a[1] + 96);
                        ctx.lineTo(b[0] + 132, a[1] + 96);
                        ctx.lineTo(b[0] + 132, b[1] + 96);
                        ctx.stroke();
                    }
                }
            }
            Repeater {
                model: db.tables
                Panel {
                    id: card
                    required property int index
                    required property var modelData
                    x: points[index][0]
                    y: points[index][1]
                    width: 264
                    height: 190
                    border.color: db.table === index ? theme.secondary : theme.border
                    Choice {
                        x: 6
                        y: 6
                        width: 252
                        text: card.modelData.name
                        checked: db.table === card.index
                        onClicked: db.table = card.index
                    }
                    ListView {
                        x: 12
                        y: 48
                        width: 242
                        height: 134
                        clip: true
                        model: card.modelData.fields
                        ScrollBar.vertical: SlimBar {}
                        delegate: Heading {
                            width: 242
                            height: 22
                            text: (modelData.key || "·") + "   " + modelData.name + "    " + modelData.kind
                            font.pixelSize: 12
                            color: modelData.key ? theme.secondary : theme.muted
                        }
                    }
                }
            }
        }
    }
    ListView {
        Layout.fillWidth: true
        Layout.preferredHeight: Math.min(118, diagram.height * .26)
        clip: true
        model: db.info.edges
        ScrollBar.vertical: SlimBar {}
        delegate: Heading {
            text: modelData.child + "." + modelData.field + "    →    " + modelData.parent + "." + modelData.remote + "     /     " + modelData.ratio + " parent per row"
            color: diagram.active(modelData) ? theme.secondary : theme.muted
            width: ListView.view.width - 12
            wrapMode: Text.Wrap
            font.pixelSize: 13
            bottomPadding: 7
            Accessible.name: text
        }
    }
}
