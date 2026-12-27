import QtQuick
import QtQuick.Layouts
import QtQuick.Controls
import QtQuick.Dialogs as Native

ColumnLayout {
    id: view
    objectName: "healthPage"
    property var h: health.data
    readonly property var samples: health.resources
    property bool preview: false
    Component.onCompleted: {
        health.visible(true);
        if (!h.checks.length)
            health.refresh(false);
    }
    Component.onDestruction: if (health)
        health.visible(false)
    spacing: 10
    Flow {
        Layout.fillWidth: true
        spacing: 8
        Choice {
            text: "Quick check"
            enabled: !view.h.busy
            onClicked: health.refresh(false)
        }
        Choice {
            objectName: "detailed"
            text: "Verify integrity"
            primary: true
            enabled: !view.h.busy
            onClicked: health.refresh(true)
        }
        Choice {
            text: view.preview ? "Return to checks" : "Preview JSON"
            enabled: view.h.checks.length > 0 && !view.h.busy
            onClicked: {
                view.preview = !view.preview;
                if (view.preview)
                    health.preview();
                scroll.contentY = 0;
            }
        }
        Choice {
            visible: view.preview && !!view.h.preview
            text: "Save copy"
            onClicked: save.open()
        }
    }
    Native.FileDialog {
        id: save
        fileMode: Native.FileDialog.SaveFile
        currentFolder: desktopPrefs.directory
        defaultSuffix: "json"
        nameFilters: ["Diagnostics (*.json)"]
        onAccepted: health.export(selectedFile)
    }
    InfoCard {
        Layout.fillWidth: true
        title: (view.h.busy ? "Inspecting" : !view.h.checks.length ? "Awaiting inspection" : view.h.ready ? "Checks passed" : "Review required") + (view.h.checks.length ? "     /     " + (view.h.deep ? "Detailed" : "Quick · integrity unchecked") + "     /     " + view.h.stamp + " UTC   ·   " + view.h.elapsed + " s" : "")
        detail: (view.h.message ? view.h.message + "\n" : "") + "Last pass   " + (view.h.last || "—") + "   ·   Retail sync " + (liveSync.data.enabled ? liveSync.data.state : "off") + "   ·   Generic watch " + (tables.data.watch ? "on" : "off")
        accent: view.h.busy ? theme.secondary : view.h.ready ? theme.success : theme.warning
    }
    Flickable {
        id: scroll
        objectName: "healthScroll"
        Layout.fillWidth: true
        Layout.fillHeight: true
        clip: true
        contentHeight: body.height + 16
        ScrollBar.vertical: SlimBar {}
        Column {
            id: body
            width: scroll.width - 12
            spacing: 10
            InfoCard {
                width: body.width
                visible: view.preview && !!view.h.preview
                title: "Local diagnostic copy   /   JSON"
                detail: view.h.preview
            }
            InfoCard {
                width: body.width
                title: "Live resources   /   " + desktopPrefs.data.sample + " s"
                detail: view.samples.metrics
            }
            Panel {
                width: body.width
                height: 112
                Heading {
                    x: 14
                    y: 10
                    text: "Recent summed working sets   ·   MiB   /   shared memory may count more than once"
                    width: parent.width - 24
                    font.pixelSize: 13
                    color: theme.muted
                }
                Row {
                    anchors {
                        left: parent.left
                        bottom: parent.bottom
                        margins: 14
                    }
                    spacing: 2
                    Repeater {
                        model: view.samples.history
                        Rectangle {
                            required property real modelData
                            width: Math.min(30, (body.width - 30) / 60 - 2)
                            height: Math.max(1, 54 * modelData / Math.max(...view.samples.history))
                            y: 54 - height
                            color: theme.secondary
                            radius: 2
                            HoverHandler {
                                id: hover
                            }
                            ToolTip.visible: hover.hovered
                            ToolTip.text: modelData + " MiB"
                        }
                    }
                }
            }
            Repeater {
                model: view.h.checks
                InfoCard {
                    required property var modelData
                    width: body.width
                    title: (modelData.ok ? "Pass" : "Review") + "     /     " + modelData.title
                    detail: modelData.detail + (modelData.title === "Retail sources" && view.h.verification ? "\nLast checksum match   " + view.h.verification + " UTC" : "")
                    accent: modelData.ok ? theme.ink : theme.warning
                }
            }
        }
    }
}
