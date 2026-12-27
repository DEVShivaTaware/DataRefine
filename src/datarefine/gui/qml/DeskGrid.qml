import QtQuick
import QtQuick.Controls

Panel {
    id: grid
    property var payload: desk.output
    property var fields: payload?.headers || []
    property var records: payload?.rows || []
    property int span: Math.max(180, Math.floor((width - 20) / Math.max(fields.length, 1)))
    ListView {
        Accessible.name: "Verified result rows"
        activeFocusOnTab: true
        keyNavigationEnabled: true
        Keys.onRightPressed: contentX=Math.min(Math.max(0,contentWidth-width),contentX+grid.span)
        Keys.onLeftPressed: contentX=Math.max(0,contentX-grid.span)
        highlight:Rectangle{color:theme.selected;border.color:theme.focus}
        anchors.fill: parent
        anchors.margins: 8
        clip: true
        reuseItems: true
        model: grid.records
        contentWidth: grid.span * grid.fields.length
        flickableDirection: Flickable.HorizontalAndVerticalFlick
        ScrollBar.horizontal: SlimBar {}
        ScrollBar.vertical: SlimBar {}
        headerPositioning: ListView.OverlayHeader
        header: Rectangle {
            z: 3
            height: 55
            width: grid.span * grid.fields.length
            color: theme.border
            Row {
                Repeater {
                    model: grid.fields
                    Heading {
                        width: grid.span
                        height: 55
                        leftPadding: 10
                        rightPadding: 6
                        verticalAlignment: Text.AlignVCenter
                        text: modelData.replace(/_/g, " ")
                        font.pixelSize: 13
                        color: theme.secondary
                        wrapMode: Text.Wrap
                    }
                }
            }
        }
        delegate: Rectangle {
            id: row
            Accessible.role:Accessible.ListItem
            Accessible.name:modelData.join(' ')
            required property int index
            required property var modelData
            width: grid.span * grid.fields.length
            height: 38
            color: ListView.isCurrentItem && ListView.view.activeFocus ? theme.selected : index % 2 ? theme.sidebar : theme.card
            Row {
                Repeater {
                    model: row.modelData
                    Heading {
                        width: grid.span
                        height: 38
                        leftPadding: 10
                        rightPadding: 8
                        font.pixelSize: 13
                        verticalAlignment: Text.AlignVCenter
                        readonly property string field: grid.fields[index] || ""
                        readonly property bool numeric: /^-?\d+(\.\d+)?$/.test(modelData) && !["invoice_number","stock_code"].includes(field)
                        readonly property bool money: /(_candidate_sales|_amount|_order_value|_absolute_change|_monetary|unit_price|cancellation_value)$/.test(field)
                        horizontalAlignment: numeric ? Text.AlignRight : Text.AlignLeft
                        text: numeric && money ? win.sterling(modelData) : modelData || "—"
                        HoverHandler {
                            id: hover
                        }
                        ToolTip.visible: hover.hovered && truncated
                        ToolTip.text: text.replace(/&/g, "&amp;").replace(/</g, "&lt;")
                    }
                }
            }
        }
    }
    Heading {
        anchors.centerIn: parent
        visible: !grid.records.length
        text: desk.running ? "Loading rows…" : "No rows"
        font.pixelSize: 15
    }
}
