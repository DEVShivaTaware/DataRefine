import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Dialogs as Native

Item {
    id: desk
    required property bool books
    readonly property var api: books ? bookDesk : dbDesk
    property var state: null
    property var output: null
    property string running: ""
    property string message: ""
    property bool failed: false
    property bool outdated: false
    property string extension: "csv"
    property alias content: body.item
    function request(op, args) {
        if (running === "save")
            return;
        running = op;
        message = "";
        failed = false;
        output = null;
        api.request(op, args);
    }
    function refresh() {
        if (running === "save") {
            delayed = true;
            return;
        }
        request(books ? "books" : "db", {});
    }
    property bool delayed: false
    function exportFile(ext) {
        extension = ext.toLowerCase();
        save.open();
    }
    Component.onCompleted: refresh()
    Connections {
        target: desk.api
        function onConfirm() {
            confirm.open();
        }
        function onResult(op, data, error) {
            desk.running = "";
            desk.failed = !!error;
            desk.message = error;
            if (op === "db" || op === "books") {
                desk.outdated = !!error;
                if (!error) {
                    desk.state = data;
                    body.item.reset();
                    desk.message = data.elapsed===0?"Verified generation loaded":(desk.books ? "Inventory checked" : "Metadata loaded") + " in " + data.elapsed + " ms";
                }
            } else if (op === "save") {
                if (!error)
                    desk.message = "Export complete";
                if (desk.delayed) {
                    desk.delayed = false;
                    desk.refresh();
                }
            } else if (!error) {
                desk.output = data;
                desk.message = (op === "open" ? "Preview ready" : "Completed") + " in " + data.elapsed + " ms";
                reveal.restart();
            }
        }
    }
    Native.FileDialog {
        id: save
        title: "Save outside the project"
        currentFolder:desktopPrefs.directory
        fileMode: Native.FileDialog.SaveFile
        defaultSuffix: desk.extension
        nameFilters: [desk.extension.toUpperCase() + " (*." + desk.extension + ")"]
        options: Native.FileDialog.DontConfirmOverwrite
        onAccepted: {
            desk.running = "save";
            desk.api.save(selectedFile);
        }
    }
    Native.MessageDialog {
        id: confirm
        title: "Replace file?"
        text: "Overwrite this file with the approved export?"
        buttons: Native.MessageDialog.Yes | Native.MessageDialog.No
        onButtonClicked: (button, role) => desk.api.approve(button === Native.MessageDialog.Yes)
    }
    ColumnLayout {
        anchors.fill: parent
        spacing: 10
        RowLayout {
            Layout.fillWidth: true
            Badge {
                label: desk.outdated ? "Earlier snapshot" : desk.running ? "Working" : desk.state?.stale ? "Identity mismatch" : desk.state ? (desk.books ? "Local reports" : "Analyst  /  Read only") : "Unavailable"
                tone: desk.outdated || desk.state?.stale || !desk.state ? theme.warning : theme.success
            }
            Heading {
                Layout.fillWidth: true
                text: desk.running ? (desk.running === "books" ? "Verifying report inventory…" : desk.running === "save" ? "Saving…" : "Loading…") : desk.message
                color: desk.failed ? theme.warning : theme.muted
                font.pixelSize: 13
                wrapMode: Text.Wrap
            }
            Choice {
                visible: !!desk.running
                text: "Cancel"
                onClicked: desk.api.cancel()
            }
            Choice {
                enabled: !desk.running
                text: desk.books ? "Revalidate" : "Inspect again"
                onClicked: desk.refresh()
            }
        }
        Loader {
            id: body
            Layout.fillWidth: true
            Layout.fillHeight: true
            visible: !!desk.state
            enabled: !desk.running
            sourceComponent: desk.books ? reports : database
            NumberAnimation {
                id: reveal
                target: body
                property: "opacity"
                from: .65
                to: 1
                duration: theme.duration
            }
        }
        Loader {
            visible: active
            active: !desk.state && !!desk.running
            Layout.fillWidth: true
            Layout.fillHeight: true
            sourceComponent: Component {
                Item {
                    Skeleton {
                        anchors.fill: parent
                    }
                }
            }
        }
        Notice {
            visible: !desk.state && !desk.running
            Layout.fillWidth: true
            Layout.fillHeight: true
            title: "Snapshot unavailable"
            detail: "Check local services and reports, then retry."
        }
    }
    Component {
        id: reports
        ReportShelf {}
    }
    Component {
        id: database
        DatabaseView {}
    }
}
