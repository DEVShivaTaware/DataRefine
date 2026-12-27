import QtQuick
import QtQuick.Controls

Panel {
    id: details
    property var record: null
    property var reasons: ["No safe description was found.", "Recovered from one consistent stock-code description.", "Matches an earlier full source row. Retained for review.", "Quantity outside the raw IQR fences.", "Price outside the raw IQR fences.", "Quantity is below zero.", "Unit price is zero.", "Unit price is below zero.", "Placeholder text retained.", "Possible administrative code.", "No units recorded.", "Invoice begins with C."]
    Connections {
        target: view
        function onSelectedChanged() {
            if (view.selected)
                details.record = view.selected;
        }
    }
    width: view.selected ? Math.min(375, view.width) : 0
    visible: width > 0
    clip: true
    border.color: theme.primary
    Behavior on width {
        NumberAnimation {
            duration: theme.duration
            easing.type: theme.curve
        }
    }
    MouseArea {
        anchors.fill: parent
    }
    Flickable {
        anchors.fill: parent
        anchors.margins: 16
        clip: true
        contentHeight: info.height
        ScrollBar.vertical: SlimBar {}
        Column {
            id: info
            spacing: 10
            width: 325
            Row {
                spacing: 34
                Heading {
                    text: "Transaction details"
                    width: 217
                }
                Choice {
                    text: "Close"
                    onClicked: view.selected = null
                }
            }
            Badge {
                label: details.record?.flags[1] ? "Recovered description" : details.record?.flags[0] ? "Missing description" : "Observed · normalized"
                tone: theme.secondary
            }
            Repeater {
                model: details.record?.cells || []
                Column {
                    required property int index
                    required property string modelData
                    spacing: 2
                    Heading {
                        font.pixelSize: 12
                        color: theme.muted
                        text: view.labels[index]
                    }
                    Heading {
                        width: 320
                        wrapMode: Text.Wrap
                        font.pixelSize: 14
                        text: modelData && (index === 4 || index === 5) ? win.sterling(modelData) : modelData || "—"
                    }
                }
            }
            Heading {
                text: "Cleaning flags"
                font.pixelSize: 16
            }
            Heading {
                visible: details.record ? !view.flags(details.record) : false
                text: "No displayed flags"
                color: theme.muted
                font.pixelSize: 13
            }
            Repeater {
                model: details.record?.flags || []
                Heading {
                    required property bool modelData
                    required property int index
                    visible: modelData
                    width: 320
                    wrapMode: Text.Wrap
                    font.pixelSize: 13
                    color: theme.warning
                    text: view.flagLabels[index] + "   ·   " + details.reasons[index]
                }
            }
        }
    }
}
