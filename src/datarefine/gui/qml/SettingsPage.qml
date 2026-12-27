import QtQuick
import QtQuick.Controls
import QtQuick.Controls.Basic as Basic
import QtQuick.Layouts

ColumnLayout {
    id: view
    objectName: "settings"
    spacing: 12
    readonly property var p: desktopPrefs.data
    readonly property var h: health.data
    readonly property var v: tables.data.view
    readonly property var live: liveSync.data
    readonly property int current: win.section
    readonly property var names: ["General", "Appearance", "Accessibility", "Charts", "Synchronization", "Datasets", "Database", "Performance", "Privacy & security", "Reports & exports", "Advanced", "About", "Help"]
    readonly property var controls: [[["startup", "Start page", win.pages], ["remember", "Resume last page"], ["resume", "Reopen last dataset"], ["collapsed", "Collapse sidebar"], ["rows", "Explorer rows", [25, 50, 100]], ["confirm", "Confirm library shortcut"], ["notices", "Save notifications"]], [["theme", "Color theme", ["Dark", "Light", "System"]], ["contrast", "High contrast"], ["scale", "Interface size", [100, 110, 120]]], [["motion", "Animation", ["Standard", "Reduced", "Off"]], ["focus", "Enhanced focus"], ["scale", "Text & controls", [100, 110, 120]], ["contrast", "High contrast"]], [["animation", "Animate charts"], ["palette", "Series palette", ["Classic", "Accessible"]], ["tips", "Show tooltips"], ["legends", "Show legends"], ["compact", "Compact axis numbers"]], [["poll", "Fallback poll · seconds", [3, 5, 10, 30]], ["delay", "Event debounce · ms", [850, 1500, 3000]]], [], [], [["sample", "Resource interval · seconds", [2, 3, 5, 10]]], [], [["folder", "Start save dialogs in", ["Documents", "Downloads", "Home"]], ["preview", "Open previews on selection"], ["compact", "Compact chart axes"]], [], [], []]
    readonly property var copy: ["Startup and resume apply on the next launch. Resume takes priority. Window position and sidebar state are saved on close. Explorer size applies to new sessions.", "System follows the Qt desktop color scheme. Size is a percentage of the native layout and adapts to available space.", "Choose 100% for standard, 110% for larger or 120% for extra large. Reduced and Off both suppress decorative motion. System motion reduction takes precedence. Progress remains visible.", "Accessible adds patterns and distinct hues. Compact affects supported axes only. Detailed values retain source units and GBP precision. Static report artwork is unchanged.", "CSV monitoring is opt-in per session. Configure the retail inbox in Pipeline Monitor or watch the selected generic CSV in its workspace. XLSX requires manual refresh. Longer intervals reduce idle checks. Detection precedes stable capture, validation and publication.", "Generic import limits   •   32 MiB   /   200,000 rows   /   80 columns   /   1.2 million cells\nRetail uses separate limits. Generic retention protects active, previous and pending versions. An older retired copy normally clears on reopen or refresh.", "Read-only diagnostics use the active analyst or isolated reader. Manage credentials outside this application. No SQL console or permission changes.", "Sampling runs only on System Health. Keep up to 60 recent samples in memory. Larger intervals reduce measurement overhead.", "Data stays local. Retail customer keys use HMAC pseudonyms. Generic private fields are excluded from analysis. Masking provides no cryptographic protection. Review every column because detection can miss sensitive data.\n\nOriginal files stay separate from managed snapshots and local PostgreSQL. Reports are verified before approved export. Analytical queries are restricted to read-only templates. Charts render locally. Monitoring waits for stable CSV snapshots and publishes only after validation. No telemetry.", "Report copies preserve the approved format and resolution. Explorer exports bounded CSV. Diagnostics use JSON. Native save dialogs and overwrite safeguards remain in force. Generic processed export is unavailable.", "Defaults affect desktop choices and saved window placement only. Datasets, reports, credentials, recovery copies, monitoring consent and history survive. No processing is started.", p.about + "\nLocal data preparation, quality review and analytics\nCopyright 2026 Shivam Balasaheb Taware   ·   MIT\n\nPython   /   PySide6 & Qt Quick   /   PostgreSQL   /   Apache ECharts 6.1.0\nSee LICENSE and third-party notices, including the bundled Apache license and NOTICE. UCI Online Retail II is licensed separately under CC BY 4.0.", "Ctrl+O   Open the dataset library and choose CSV or XLSX. Return to retail for the fixed Online Retail II profile. For generic files select a worksheet, review sensitive roles and cleaning policies, then review the proposal before confirming. Open a verified library entry to switch datasets.\n\nProfiling shows missing cells and distributions. An IQR flag warrants review and may be legitimate. See Datasets for generic limits.\n\nEnable watching only for approved CSV sources. Pending means a change awaits validation. A failed publication keeps earlier results. Check schema drift or interrupted publication before retrying. Use System Health for diagnostics. Never remove a pipeline lock or edit an XLSX as text.\n\nReports   Select a verified preview and Export. Choose a local destination outside the project.\n\nCtrl+,   Settings     •     Ctrl+F   Search Settings, Reports or Explorer\nCtrl+R   Refresh retail or diagnostics     •     F1   Help\nTab / Shift+Tab   Move focus     •     Space / Enter   Activate     •     Esc   Dismiss"]
    function matches(i) {
        return !filter.text || (names[i] + " " + controls[i].map(x => x[1]).join(" ") + " " + copy[i]).toLowerCase().includes(filter.text.toLowerCase());
    }
    function choose(i) {
        win.section = i;
        scroll.contentY = 0;
        if ([5, 6].includes(i) && !h.checks.length)
            health.refresh(false);
    }
    Component.onCompleted: choose(current)
    onCurrentChanged: {
        scroll.contentY = 0;
        if (current === 12)
            filter.clear();
    }
    Shortcut {
        sequence: "Ctrl+F"
        onActivated: filter.forceActiveFocus()
    }
    Shortcut {
        sequence: "Escape"
        enabled: filter.activeFocus
        onActivated: filter.clear()
    }
    RowLayout {
        Layout.fillWidth: true
        SearchBox {
            id: filter
            objectName: "settingsSearch"
            Layout.fillWidth: true
            placeholderText: "Find a setting or topic    ·    Ctrl+F"
            onTextEdited: {
                for (let i = 0; i < names.length; i++)
                    if (view.matches(i)) {
                        view.choose(i);
                        break;
                    }
            }
        }
        Heading {
            visible: text.length > 0
            Layout.maximumWidth: view.width * 0.45
            font.pixelSize: 13
            color: theme.secondary
            text: view.p.message
            ToolTip.visible: hint.hovered
            ToolTip.text: text
            HoverHandler {
                id: hint
            }
        }
        Choice {
            text: "Help  F1"
            onClicked: {
                filter.clear();
                view.choose(12);
            }
        }
    }
    Flow {
        id: tabs
        Layout.fillWidth: true
        spacing: 5
        Repeater {
            model: view.names
            Choice {
                required property string modelData
                required property int index
                objectName: "section" + index
                visible: view.matches(index)
                text: modelData
                checked: view.current === index
                onClicked: view.choose(index)
            }
        }
    }
    Flickable {
        id: scroll
        objectName: "settingsScroll"
        Layout.fillWidth: true
        Layout.fillHeight: true
        clip: true
        contentHeight: body.height + 12
        ScrollBar.vertical: SlimBar {}
        Column {
            id: body
            width: scroll.width - 12
            spacing: 10
            InfoCard {
                width: parent.width
                title: view.matches(view.current) ? view.names[view.current] : "No matching topic"
                detail: view.matches(view.current) ? view.copy[view.current] : "Try a shorter phrase."
                accent: theme.secondary
            }
            Repeater {
                model: view.matches(view.current) ? view.controls[view.current] : []
                Panel {
                    id: line
                    onActiveFocusChanged: if (activeFocus)
                        scroll.contentY = Math.max(0, Math.min(y, Math.max(scroll.contentY, y + height - scroll.height)))
                    required property var modelData
                    property string key: modelData[0]
                    width: body.width
                    height: 56
                    RowLayout {
                        anchors.fill: parent
                        anchors.margins: 10
                        Heading {
                            Layout.fillWidth: true
                            font.pixelSize: 14
                            text: line.modelData[1]
                        }
                        Basic.ComboBox {
                            id: combo
                            onActiveFocusChanged: if (activeFocus)
                                scroll.contentY = Math.max(0, Math.min(line.y, Math.max(scroll.contentY, line.y + line.height - scroll.height)))
                            visible: !!line.modelData[2]
                            Layout.preferredWidth: Math.min(body.width * .49, 250)
                            objectName: "set_" + line.key
                            Accessible.name: line.modelData[1]
                            model: line.modelData[2] || []
                            currentIndex: line.key === "startup" ? view.p.startup : model.indexOf(view.p[line.key])
                            onActivated: i => desktopPrefs.setValue(line.key, line.key === "startup" ? i : model[i])
                        }
                        Choice {
                            onActiveFocusChanged: if (activeFocus)
                                scroll.contentY = Math.max(0, Math.min(line.y, Math.max(scroll.contentY, line.y + line.height - scroll.height)))
                            visible: !line.modelData[2]
                            Layout.preferredWidth: 82
                            Accessible.name: line.modelData[1] + " " + text
                            objectName: "toggle_" + line.key
                            checked: line.key === "collapsed" ? win.collapsed : !!view.p[line.key]
                            text: checked ? "On" : "Off"
                            onClicked: {
                                let value = !checked;
                                desktopPrefs.setValue(line.key, value);
                                if (line.key === "collapsed")
                                    win.collapsed = value;
                            }
                        }
                    }
                }
            }
            InfoCard {
                visible: view.current === 4
                width: body.width
                title: "Retail  ·  " + (view.live.enabled ? "Watching" : "Off") + "    /    Generic  ·  " + (tables.data.watch ? "Watching" : "Off")
                detail: view.live.path + "   ·   " + view.live.state + (view.live.pending ? "   ·   Pending" : "") + "\nLast verified " + (view.live.last || "—") + "   ·   " + view.live.history.length + " history entries\n" + (view.v.name ? view.v.name + "   /   " + view.v.format + "   ·   " + view.v.updated + "   ·   " + tables.data.status : "No active generic dataset")
            }
            InfoCard {
                visible: view.current === 5
                width: body.width
                title: "Active   /   " + (view.v.name || "UCI Online Retail II")
                detail: tables.data.status
            }
            Repeater {
                model: [5, 6].includes(view.current) ? view.h.checks.filter(r => (view.current === 5 ? ["Storage", "Generic snapshot", "Retail sources"] : ["Active database", "Docker Compose and engine"]).includes(r.title)) : []
                InfoCard {
                    required property var modelData
                    width: body.width
                    title: modelData.title
                    detail: modelData.detail
                }
            }
            Flow {
                width: parent.width
                spacing: 8
                Choice {
                    visible: [5, 6, 7].includes(view.current)
                    text: view.h.busy ? "Inspecting…" : "Refresh inspection"
                    enabled: !view.h.busy
                    onClicked: health.refresh(false)
                }
                Choice {
                    visible: [5, 6, 7].includes(view.current)
                    text: "System Health"
                    onClicked: win.page = 11
                }
                Choice {
                    visible: view.current === 5
                    text: view.h.retired ? "Review retired copy" : "No confirmed cleanup"
                    enabled: !!view.h.retired && !tables.data.busy && !tables.data.watch && !view.h.busy
                    onClicked: {
                        approval.generation = view.h.retired;
                        approval.open();
                    }
                }
                Choice {
                    visible: view.current === 10
                    objectName: "restore"
                    text: "Restore default settings"
                    onClicked: {
                        approval.generation = "";
                        approval.open();
                    }
                }
            }
        }
    }
    Basic.Dialog {
        id: approval
        parent: Overlay.overlay
        objectName: "settingsConfirmation"
        property string generation: ""
        modal: true
        focus: true
        closePolicy: Popup.CloseOnEscape
        onOpened: standardButton(Dialog.Cancel).forceActiveFocus(Qt.TabFocusReason)
        anchors.centerIn: Overlay.overlay
        width: Math.min(460, win.width - 48)
        title: generation ? "Remove retired copy?" : "Restore desktop defaults?"
        standardButtons: Dialog.Ok | Dialog.Cancel
        contentItem: Heading {
            font.pixelSize: 14
            wrapMode: Text.Wrap
            text: approval.generation ? "Remove only the retired generic generation " + approval.generation.slice(0, 12) + " (" + view.h.reclaim + " plus its database schema). This cannot be undone. Active and previous copies stay protected." : "Reset appearance, navigation, window, monitoring intervals and export preferences. Keep all datasets, reports, credentials and synchronization history."
        }
        onClosed: filter.forceActiveFocus()
        onAccepted: {
            if (generation)
                tables.request("cleanup", {
                    approved: true,
                    id: view.v.id,
                    generation: generation
                });
            else {
                desktopPrefs.restore(true);
                win.collapsed = win.width < theme.compact;
                win.width = Math.min(1250, Screen.desktopAvailableWidth);
                win.height = Math.min(830, Screen.desktopAvailableHeight);
            }
        }
    }
}
