import QtQuick
import QtQuick.Layouts
import QtQuick.Controls
import QtQuick.Controls.Basic as Basic

Panel {
    id: card
    objectName: "syncPanel"
    property var s: liveSync.data
    property bool expanded: false
    height: contents.height + 28
    Column {
        id: contents
        x: 16
        y: 14
        width: parent.width - 32
        spacing: 9
        RowLayout {
            width: parent.width
            Heading {
                Layout.fillWidth: true
                text: "Retail CSV   /   Isolated sync"
                font.pixelSize: 16
            }
            Badge {
                label: s.enabled ? "Watching" : "Auto-sync off"
                tone: s.enabled ? theme.success : theme.muted
            }
        }
        Heading {
            width: parent.width
            text: s.path
            font.pixelSize: 13
            color: theme.muted
            wrapMode: Text.WrapAnywhere
        }
        Heading {
            width: parent.width
            text: s.state + (s.pending ? "   •   Newer changes pending" : "") + (s.strategy ? "    /    " + s.strategy : "")
            color: s.busy ? theme.secondary : s.state === "Updated" ? theme.success : theme.warning
            wrapMode: Text.Wrap
            font.pixelSize: 14
        }
        Heading {
            width: parent.width
            visible: !!s.active
            text: "Published " + s.active.slice(0, 12) + "     •     " + s.last.slice(0, 19) + " UTC    /    Source " + s.source.slice(0, 16)
            font.pixelSize: 12
            color: theme.muted
        }
        Heading {
            visible: !!s.detected
            width: parent.width
            text: "Last source observation   " + s.detected + " UTC"
            font.pixelSize: 12
            color: theme.muted
        }
        Flow {
            width: parent.width
            spacing: 6
            Choice {
                objectName: "watchToggle"
                text: s.enabled ? "Disable auto-sync" : "Enable auto-sync"
                primary: !s.enabled
                enabled: s.enabled || (!monitor.data.busy && !s.busy)
                onClicked: if (s.enabled)
                    liveSync.watch(false)
                else {
                    prompt.autoMode = true;
                    prompt.open();
                }
            }
            Choice {
                text: "Synchronize now"
                enabled: !s.busy && !monitor.data.busy
                onClicked: {
                    prompt.autoMode = false;
                    prompt.open();
                }
            }
            Choice {
                text: "Cancel sync"
                visible: s.busy
                onClicked: liveSync.cancel()
            }
            Choice {
                text: "History  " + s.history.length
                checked: card.expanded
                onClicked: card.expanded = !card.expanded
            }
        }
        Heading {
            visible: card.expanded
            width: parent.width
            text: s.history.join("\n") || "No synchronization attempts"
            wrapMode: Text.Wrap
            font.pixelSize: 12
            color: theme.muted
        }
        Heading {
            width: parent.width
            text: s.busy ? "Earlier results stay visible. Disabling stops future requests. Cancellation waits for a safe stage boundary." : s.active ? "Isolated dataset. Table pages and report selection reset on publication. The original CLI remains separate." : "Only the managed copy is watched. Never edit the original raw files."
            font.pixelSize: 12
            color: theme.muted
            wrapMode: Text.Wrap
        }
    }
    Basic.Dialog {
        id: prompt
        property bool autoMode: true
        anchors.centerIn: Overlay.overlay
        parent: Overlay.overlay
        width: Math.min(510, win.width - 60)
        title: autoMode ? "Enable session monitoring?" : "Process this copy once?"
        modal: true
        focus: true
        closePolicy: Popup.CloseOnEscape
        onOpened: standardButton(Dialog.Cancel).forceActiveFocus(Qt.TabFocusReason)
        standardButtons: Dialog.Ok | Dialog.Cancel
        contentItem: Label {
            wrapMode: Text.WrapAnywhere
            text: "Source   " + card.s.path + "\nCurrent identity   " + (card.s.source || win.snapshot.identity || "No verified source") + "\n\nUse a separate Online Retail II CSV with a final newline. Stable changes rebuild statistics, an isolated PostgreSQL service and all reports. This may take minutes and several GiB. The original files and database stay separate.\n\nFailures keep the previous verified view. Restore the CSV and retry. Monitoring stops on exit. The published generation persists."
        }
        onAccepted: if (autoMode)
            liveSync.watch(true)
        else
            liveSync.now()
    }
}
