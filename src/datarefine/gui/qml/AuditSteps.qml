import QtQuick
import QtQuick.Layouts
import QtQuick.Controls
import QtQuick.Dialogs as Native

Column {
    id: list
    objectName: "auditSteps"
    spacing: 8
    property string query: ""
    property string group: "All"
    property int order: 0
    property int opened: -1
    property bool reports: false
    property string message: ""
    property bool saving: false
    property int progress: 0
    readonly property var filtered: (page.snapshot?.operations || []).filter(o => (group === "All" || o.group === group) && [o.name, o.name.replace(/_/g, " "), o.rule, o.field, o.issue].join(" ").toLowerCase().includes(query.toLowerCase().trim())).sort((a, b) => order === 0 ? a.id - b.id : order === 1 ? b.affected - a.affected : a.name.localeCompare(b.name))
    function fmt(x) {
        return Number(x).toLocaleString(Qt.locale("en_US"), "f", 0);
    }
    Connections {
        target: cleaning
        function onDone(status) {
            list.saving = false;
            list.message = status;
            hide.restart();
        }
        function onProgress(value) {
            list.progress = value;
        }
        function onConfirm() {
            confirm.open();
        }
    }
    Timer {
        id: hide
        interval: 4000
        onTriggered: list.message = ""
    }
    Native.FileDialog {
        id: save
        title: "Export filtered audit steps outside the project"
        currentFolder:desktopPrefs.directory
        fileMode: Native.FileDialog.SaveFile
        defaultSuffix: "csv"
        nameFilters: ["CSV files (*.csv)"]
        options: Native.FileDialog.DontConfirmOverwrite
        onAccepted: {
            list.saving = true;
            list.progress = 0;
            cleaning.save(selectedFile, list.filtered.map(o => o.id));
        }
    }
    Native.MessageDialog {
        id: confirm
        title: "Replace CSV?"
        text: "Replace the selected CSV with these audit steps?"
        buttons: Native.MessageDialog.Yes | Native.MessageDialog.No
        onButtonClicked: (button, role) => cleaning.approve(button === Native.MessageDialog.Yes)
    }
    RowLayout {
        width: parent.width
        SearchBox {
            Layout.fillWidth: true
            Layout.minimumWidth: 65
            placeholderText: "Search operations"
            text: list.query
            onTextEdited: list.query = text
        }
        Choice {
            text: ["Step ↑", "Affected ↓", "Name ↑"][list.order]
            onClicked: list.order = (list.order + 1) % 3
        }
        Choice {
            visible: page.section === 10
            text: "Reports"
            checked: list.reports
            onClicked: list.reports = !list.reports
        }
        Choice {
            visible: page.section === 10
            text: list.saving ? "Cancel " + list.progress : "Export CSV"
            primary: true
            enabled: list.saving || (list.filtered.length > 0 && !page.loading)
            onClicked: list.saving ? cleaning.cancel() : save.open()
        }
    }
    Flow {
        width: parent.width
        spacing: 6
        Repeater {
            model: ["All", "Validation", "Normalization", "Signals", "Protection"]
            Choice {
                required property string modelData
                text: modelData
                checked: list.group === text
                onClicked: list.group = text
            }
        }
        Heading {
            text: "   " + list.filtered.length + " steps"
            font.pixelSize: 13
            color: theme.muted
            height: 34
            verticalAlignment: Text.AlignVCenter
        }
    }
    Heading {
        height: opacity ? 24 : 0
        opacity: list.message ? 1 : 0
        text: list.message
        color: theme.secondary
        font.pixelSize: 14
        Behavior on opacity {
            NumberAnimation {
                duration: theme.duration
            }
        }
    }
    Column {
        width: parent.width
        spacing: 8
        visible: list.reports && page.section === 10
        Heading {
            text: "Verified report extracts   /   Audit " + (page.snapshot?.audit || "") + "…"
            font.pixelSize: 15
        }
        ProfileTable {
            width: parent.width
            headers: ["Approved report", "Verified content"]
            contentRows: page.snapshot?.reports || []
        }
    }
    Notice {
        width: parent.width
        height: 130
        visible: !list.filtered.length
        title: "No matching operations"
        detail: "Try a different search or filter."
    }
    Repeater {
        model: list.filtered
        Panel {
            id: entry
            required property int index
            required property var modelData
            property bool expanded: list.opened === modelData.id
            width: list.width
            height: 55 + (expanded ? details.height + 20 : 0)
            clip: true
            border.color: expanded || button.visualFocus ? theme.focus : button.hovered ? theme.primary : theme.border
            Behavior on border.color {
                ColorAnimation {
                    duration: theme.hover
                }
            }
            Behavior on height {
                NumberAnimation {
                    duration: theme.duration
                    easing.type: theme.curve
                }
            }
            SequentialAnimation on opacity {
                NumberAnimation {
                    from: 0
                    to: 0
                    duration: theme.reduced ? 0 : entry.index * 22
                }
                NumberAnimation {
                    from: 0
                    to: 1
                    duration: theme.duration
                }
            }
            AbstractButton {
                id: button
                objectName: "operation" + entry.modelData.id
                width: parent.width
                height: 54
                hoverEnabled: true
                Accessible.name: entry.modelData.name + " " + entry.modelData.affected + " lines"
                onClicked: list.opened = entry.expanded ? -1 : entry.modelData.id
                contentItem: RowLayout {
                    spacing: 10
                    Heading {
                        leftPadding: 14
                        font.pixelSize: 14
                        color: theme.secondary
                        text: String(entry.modelData.id).padStart(2, "0")
                    }
                    Heading {
                        Layout.fillWidth: true
                        font.pixelSize: 14
                        text: entry.modelData.name.replace(/_/g, " ")
                    }
                    Heading {
                        visible: !page.compact
                        font.pixelSize: 12
                        color: theme.muted
                        text: entry.modelData.group
                        Layout.preferredWidth: 125
                    }
                    Heading {
                        font.pixelSize: 13
                        text: list.fmt(entry.modelData.affected) + " affected"
                        Layout.preferredWidth: 142
                        horizontalAlignment: Text.AlignRight
                    }
                    Badge {
                        label: "Verified"
                        tone: theme.success
                    }
                    Heading {
                        rightPadding: 14
                        font.pixelSize: 17
                        text: entry.expanded ? "−" : "+"
                    }
                }
            }
            Column {
                id: details
                x: 16
                y: 57
                width: entry.width - 32
                spacing: 6
                Repeater {
                    model: [entry.modelData.name + "   /   " + entry.modelData.field, entry.modelData.issue + "   →   " + entry.modelData.rule, entry.modelData.reason, "In " + list.fmt(entry.modelData.before) + "   /   Out " + list.fmt(entry.modelData.after) + "   /   Modified " + list.fmt(entry.modelData.modified) + "   /   Flagged " + list.fmt(entry.modelData.flagged), "Removed " + entry.modelData.removed + "   /   Quarantined " + entry.modelData.quarantined + "   /   Policy " + page.snapshot?.policy, "Captured " + entry.modelData.stamp + "   /   Measured " + entry.modelData.seconds.toFixed(4) + " s"]
                    Heading {
                        required property string modelData
                        width: details.width
                        text: modelData
                        font.pixelSize: 13
                        wrapMode: Text.Wrap
                        color: theme.muted
                    }
                }
            }
        }
    }
}
