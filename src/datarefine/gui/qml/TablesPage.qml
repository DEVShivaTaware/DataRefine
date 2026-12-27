import QtQuick
import QtQuick.Controls
import QtQuick.Controls.Basic as Basic
import QtQuick.Layouts
import QtQuick.Dialogs as Native

ColumnLayout {
    id: desk
    objectName: "tablesPage"
    spacing: 10
    property var d: tables.data
    property var v: d.view
    property var p: d.preview
    property var report: d.step === "review" ? d.proposal : v.profile || ({})
    property bool active: d.step === "active"
    property string sourceUrl: ""
    property var columns: []
    property var options: ({})
    property string datasetName: ""
    property bool removeDuplicates: false
    property string confirmOp: ""
    property var confirmArgs: ({})
    property string confirmText: ""
    property string previousStep: ""
    property int selection: 0
    property bool picker: false
    function request(op, args) {
        tables.request(op, args || {});
    }
    function ask(op, args, explanation) {
        confirmOp = op;
        confirmArgs = args;
        confirmText = explanation;
        confirm.open();
    }
    function preview(url, o) {
        sourceUrl = url;
        request("preview", {
            url: url,
            options: o
        });
    }
    function file(url) {
        options = {};
        removeDuplicates = false;
        datasetName = "New table";
        preview(url, {});
    }
    function change(i, k, val) {
        let copy = columns.slice();
        copy[i] = Object.assign({}, copy[i]);
        copy[i][k] = val;
        columns = copy;
    }
    function review() {
        request("review", {
            columns: columns,
            drop: removeDuplicates
        });
    }
    function openLibrary() {
        picker = false;
        request("library");
    }
    function back() {
        request("retail");
    }
    function charts(mode, x, y) {
        request("chart", {
            mode: mode,
            x: x,
            y: y,
            agg: "Count",
            group: "Month",
            filter: ""
        });
    }
    function apply() {
        if (d.busy)
            return;
        if (d.step === "retail") {
            win.page = 0;
            win.tablesOpen = false;
            return;
        }
        if (d.step==="sheets") options=p.options;
        if (d.step === "schema" && (d.status.startsWith("Sample"))) {
            columns = JSON.parse(JSON.stringify(p.columns));
            options = p.options;
            selection = 0;
            picker = false;
        }
        if (active && previousStep !== "active") {
            if (!win.resuming) win.page = 0;
            win.resuming=false;
            selection = 0;
        }
        if (previousStep !== d.step)
            scroll.contentY = 0;
        previousStep = d.step;
    }
    Connections {
        target: tables
        function onChanged() {
            desk.apply();
        }
    }
    Connections {
        target: win
        function onPageChanged() {
            scroll.contentY = 0;
        }
    }
    Native.FileDialog {
        id: choose
        title: "Import a local table"
        nameFilters: ["Tabular files (*.csv *.xlsx)", "CSV (*.csv)", "Excel (*.xlsx)"]
        onAccepted: desk.file(selectedFile.toString())
    }
    Basic.Dialog {
        id: confirm
        objectName: "tableConfirm"
        modal: true
        focus: true
        closePolicy: Popup.CloseOnEscape
        onOpened: standardButton(Dialog.Cancel).forceActiveFocus(Qt.TabFocusReason)
        anchors.centerIn: Overlay.overlay
        parent: Overlay.overlay
        title: desk.confirmOp === "commit" ? "Approve import and transformations?" : "Confirm operation"
        width: Math.min(530, win.width - 70)
        standardButtons: Dialog.Ok | Dialog.Cancel
        contentItem: Label {
            text: desk.confirmText
            wrapMode: Text.Wrap
            textFormat: Text.PlainText
        }
        onAccepted: if (desk.confirmOp === "watch")
            tables.watch(true)
        else
            desk.request(desk.confirmOp, desk.confirmArgs)
    }
    component Line: Heading {
        font.pixelSize: 14
        width: parent.width
        wrapMode: Text.WrapAnywhere
        elide: Text.ElideNone
    }
    component Field: TextField {
        Accessible.name:placeholderText || "Dataset value"
        implicitWidth: 142
        implicitHeight: 36
        color: theme.ink
        placeholderTextColor: theme.muted
        maximumLength: 100
        background: Rectangle {
            color: theme.background
            radius: 7
            border.color: parent.activeFocus ? theme.primary : theme.border
        }
    }
    component Pick: Basic.ComboBox {
        Accessible.name:displayText
        implicitWidth: 148
        implicitHeight: 36
        background: Rectangle {
            color: theme.surface
            radius: 7
            border.color: parent.activeFocus ? theme.primary : theme.border
        }
        contentItem: Heading {
            text: parent.displayText
            leftPadding: 6
            rightPadding: 14
            font.pixelSize: 13
            verticalAlignment: Text.AlignVCenter
        }
        delegate: ItemDelegate {
            required property var modelData
            width: parent ? parent.width : 145
            contentItem: Text {
                text: modelData
                textFormat: Text.PlainText
                elide: Text.ElideRight
            }
        }
    }
    component Tile: Panel {
        default property alias details: inside.data
        width: parent.width
        height: inside.height + 32
        Column {
            id: inside
            x: 16
            y: 16
            width: parent.width - 32
            spacing: 10
        }
    }
    component Caption: Line {
        color: theme.muted
        font.pixelSize: 13
    }
    RowLayout {
        Layout.fillWidth: true
        Heading {
            Layout.fillWidth: true
            text: active ? v.name : "Import dataset"
            font.pixelSize: 24
        }
        Choice {
            text: theme.reduced ? "Motion off" : "Motion on"
            onClicked: win.reduced = !win.reduced
        }
        Choice {
            text: "Library"
            enabled: !d.busy
            onClicked: desk.openLibrary()
        }
        Choice {
            text: d.profiles[0]
            enabled: !d.busy
            onClicked: desk.back()
        }
    }
    RowLayout {
        Layout.fillWidth: true
        Badge {
            tone: d.busy ? theme.secondary : theme.success
            label: d.busy ? "Working" : d.watch ? "Watching CSV" : active ? "Generic table" : "CSV  /  XLSX"
        }
        Heading {
            Layout.fillWidth: true
            text: d.status
            font.pixelSize: 13
            color: theme.muted
            wrapMode: Text.Wrap
        }
        Choice {
            visible: d.busy
            text: "Cancel"
            onClicked: tables.cancel()
        }
    }
    ProgressBar {
        Accessible.name:desk.d.status
        Layout.fillWidth: true
        visible: d.busy
        indeterminate: !theme.reduced
    }
    Flickable {
        id: scroll
        Layout.fillWidth: true
        Layout.fillHeight: true
        clip: true
        contentWidth: width
        contentHeight: body.height + 24
        boundsBehavior: Flickable.StopAtBounds
        ScrollBar.vertical: SlimBar {}
        Column {
            id: body
            width: scroll.width - 14
            spacing: 14
            enabled: !d.busy
            Tile {
                visible: ["library","schema","sheets"].includes(d.step)
                Rectangle {
                    visible: d.step === "library"
                    width: parent.width
                    height: 126
                    radius: 11
                    color: zone.containsDrag ? theme.selected : theme.surface
                    border.color: theme.primary
                    DropArea {
                        id: zone
                        objectName: "tableDrop"
                        anchors.fill: parent
                        onDropped: drop => {
                            if (drop.hasUrls && drop.urls.length === 1) {
                                desk.file(drop.urls[0].toString());
                                drop.acceptProposedAction();
                            }
                        }
                    }
                    Column {
                        anchors.centerIn: parent
                        spacing: 9
                        Heading {
                            text: zone.containsDrag ? "Release to inspect" : "Drop one CSV or XLSX here"
                            font.pixelSize: 18
                        }
                        Choice {
                            anchors.horizontalCenter: parent.horizontalCenter
                            primary: true
                            text: "Choose local file"
                            onClicked: choose.open()
                        }
                    }
                }
                Caption {
                    text: "Generic table   /   Up to 32 MiB · 80 columns · 200,000 rows · 1.2M cells. Use Online Retail II for specialized processing."
                }
                Flow {
                    width: parent.width
                    spacing: 6
                    Choice {
                        text: "Parser options"
                        checked: desk.picker
                        onClicked: desk.picker = !desk.picker
                    }
                    Pick {
                        visible: !!p.sheets?.length
                        model: p.sheets || []
                        width: 250
                        currentIndex: d.step==="sheets"? -1 : desk.options.sheet || 0
                        displayText:currentIndex<0?"Select worksheet":currentText
                        onActivated: {
                            let o = desk.options;
                            o.sheet = currentIndex;
                            desk.preview(desk.sourceUrl, o);
                        }
                    }
                    Field {
                        visible: d.step === "schema"
                        text: desk.datasetName
                        placeholderText: "Dataset name"
                        maximumLength: 64
                        onTextEdited: desk.datasetName = text
                    }
                }
                Column {
                    visible: picker
                    width: parent.width
                    spacing: 6
                    Caption {
                        text: "Header row  /  delimiter  /  encoding  /  quote  /  escape  /  decimal  /  thousands  /  dates  /  missing tokens"
                    }
                    Flow {
                        width: parent.width
                        spacing: 6
                        SpinBox {
                            id: head
                            from: 1
                            to: 100
                            value: desk.options.header || 1
                        }
                        Pick {
                            id: delim
                            model: ["Auto", ",", ";", "Tab", "|"]
                            currentIndex: Math.max(0, ["Auto", ",", ";", "\t", "|"].indexOf(desk.options.delimiter))
                        }
                        Pick {
                            id: encoding
                            model: ["utf-8-sig", "utf-8", "cp1252", "latin-1"]
                        }
                        Pick {
                            id: quote
                            model: ['"', "'", "No quote"]
                        }
                        Pick {
                            id: escapeChar
                            model: ["No escape", "\\"]
                        }
                        Pick {
                            id: decimal
                            model: [".", ","]
                        }
                        Pick {
                            id: thousands
                            model: ["None", ",", ".", "Space"]
                        }
                        Pick {
                            id: date
                            model: ["ISO", "DMY", "MDY"]
                        }
                        Field {
                            id: tokens
                            placeholderText: "NA|NULL"
                        }
                        Choice {
                            enabled: !!desk.sourceUrl
                            text: "Preview again"
                            onClicked: desk.preview(desk.sourceUrl, {
                                sheet: desk.options.sheet || 0,
                                header: head.value,
                                delimiter: delim.currentIndex === 3 ? "\t" : delim.currentText,
                                encoding: encoding.currentText,
                                quote: quote.currentIndex === 2 ? "" : quote.currentText,
                                escape: escapeChar.currentIndex ? "\\" : "",
                                decimal: decimal.currentText,
                                thousands: ["", ",", ".", " "][thousands.currentIndex],
                                date: date.currentText,
                                tokens: tokens.text
                            })
                        }
                    }
                }
            }
            Tile {
                visible: d.step === "library"
                Line {
                    text: "Dataset library   /   " + d.items.length
                    font.pixelSize: 19
                }
                Flow {
                    width: parent.width
                    spacing: 8
                    Field {
                        id: search
                        placeholderText: "Find a dataset"
                    }
                    Pick {
                        id: order
                        model: ["Recent", "Name", "Rows"]
                    }
                    Field {
                        id: rename
                        placeholderText: "New name"
                        maximumLength: 64
                    }
                }
                Repeater {
                    model: d.items.filter(x => x.name.toLowerCase().includes(search.text.toLowerCase())).sort((a, b) => order.currentIndex === 1 ? a.name.localeCompare(b.name) : order.currentIndex === 2 ? b.rows - a.rows : 0)
                    Column {
                        required property var modelData
                        width: parent.width
                        spacing: 6
                        Rectangle {
                            width: parent.width
                            height: 1
                            color: theme.border
                        }
                        Line {
                            text: modelData.name + "    /    " + modelData.format.toUpperCase() + "    •    " + modelData.rows + " rows × " + modelData.width + " columns    •    " + (modelData.archived ? "Archived" : modelData.pending ? "Recovery pending" : modelData.available ? "Source available" : "Source offline")
                        }
                        Caption {
                            text: "Created " + modelData.created.slice(0, 10) + "   /   Verified " + modelData.updated.slice(0, 19) + "   /   Active " + modelData.active.slice(0, 10) + "   /   Prior " + (modelData.previous.slice(0, 10) || "—")
                        }
                        Flow {
                            width: parent.width
                            spacing: 6
                            Choice {
                                primary: true
                                text: "Open"
                                enabled: !modelData.archived
                                onClicked: desk.request("open", {
                                    id: modelData.id
                                })
                            }
                            Choice {
                                text: "Rename"
                                enabled: !!rename.text
                                onClicked: desk.request("rename", {
                                    id: modelData.id,
                                    name: rename.text
                                })
                            }
                            Choice {
                                text: modelData.archived ? "Restore" : "Archive"
                                onClicked: desk.request("archive", {
                                    id: modelData.id
                                })
                            }
                            Choice {
                                visible: modelData.archived
                                text: "Remove"
                                onClicked: desk.ask("remove", {
                                    id: modelData.id,
                                    approved: true
                                }, "Permanently remove all managed snapshots, reports, versions and isolated database storage for " + modelData.name + "? The original file stays in place.")
                            }
                        }
                    }
                }
            }
            Tile {
                visible: d.step === "schema"
                Line {
                    text: "01    Schema & privacy    /    " + (p.count || 0) + (p.sampled ? " sampled" : " records") + " × " + columns.length + "    •    " + (p.bytes || 0) + " bytes"
                    font.pixelSize: 18
                }
                Caption {
                    text: "First five values per column · ∅ missing. Review privacy before continuing. Protected fields stay in the private original only. Duplicate headers: " + (p.duplicateHeaders || 0)
                }
                Flow {
                    width: parent.width
                    spacing: 8
                    Choice {
                        text: removeDuplicates ? "Remove exact repeats" : "Flag exact repeats"
                        checked: removeDuplicates
                        onClicked: desk.removeDuplicates = !desk.removeDuplicates
                    }
                    Choice {
                        primary: true
                        text: "Review full profile"
                        onClicked: desk.review()
                    }
                }
                Repeater {
                    model: d.step === "schema" ? columns.length : 0
                    Column {
                        required property int index
                        property var c: desk.columns[index] || ({})
                        function set(k, val) {
                            desk.change(index, k, val);
                        }
                        width: parent.width
                        spacing: 7
                        Rectangle {
                            width: parent.width
                            height: 1
                            color: theme.border
                        }
                        Line {
                            text: (index + 1) + "    " + p.labels?.[index] + "    /    " + c.inferred + " inferred    ·    " + c.evidence
                        }
                        Caption {
                            text: ["Sensitive", "Excluded"].includes(c.role) ? "Protected • values withheld" : (c.sample || []).join("     /     ")
                        }
                        Flow {
                            width: parent.width
                            spacing: 6
                            Pick {
                                model: ["Integer", "Decimal", "Float", "Boolean", "Date", "Datetime", "Category", "Text", "Identifier", "Mixed", "Unknown"]
                                currentIndex: model.indexOf(c.kind)
                                onActivated: set("kind", currentText)
                            }
                            Pick {
                                model: ["Measure", "Currency", "Category", "Text", "Time", "Identifier", "Sensitive", "Excluded"]
                                currentIndex: model.indexOf(c.role)
                                onActivated: set("role", currentText)
                            }
                            Pick {
                                width: 169
                                model: ["Preserve", "Trim", "Casefold", "Fill constant", "Quarantine invalid", "Quarantine missing"]
                                currentIndex: model.indexOf(c.policy)
                                onActivated: set("policy", currentText)
                            }
                            Field {
                                visible: c.policy === "Fill constant"
                                text: c.constant || ""
                                placeholderText: "Fill value"
                                onTextEdited: set("constant", text)
                            }
                            Choice {
                                text: "Duplicate key"
                                checked: !!c.key
                                onClicked: set("key", !c.key)
                            }
                            Choice {
                                text: "Unique"
                                checked: !!c.unique
                                onClicked: set("unique", !c.unique)
                            }
                            Field {
                                visible: c.role === "Currency"
                                text: c.currency || ""
                                placeholderText: "ISO code (optional)"
                                maximumLength: 3
                                onTextEdited: set("currency", text.toUpperCase())
                            }
                            Choice {
                                visible: ["Measure", "Currency"].includes(c.role)
                                text: "Additive"
                                checked: !!c.additive
                                onClicked: set("additive", !c.additive)
                            }
                            Field {
                                visible: ["Measure", "Currency"].includes(c.role)
                                text: c.low || ""
                                placeholderText: "Min (optional)"
                                onTextEdited: set("low", text)
                            }
                            Field {
                                visible: ["Measure", "Currency"].includes(c.role)
                                text: c.high || ""
                                placeholderText: "Max (optional)"
                                onTextEdited: set("high", text)
                            }
                        }
                    }
                }
            }
            Tile {
                visible: d.step === "review"
                Line {
                    text: "02    Review proposed changes"
                    font.pixelSize: 19
                }
                Caption {
                    text: "Approval creates a private snapshot and isolated database. Replacements, normalization, omission and row removal lose information in the processed copy. Recover from the private original. Only confirm a currency if all amounts share that unit."
                }
                Flow {
                    width: parent.width
                    spacing: 6
                    Choice {
                        text: "Edit policies"
                        onClicked: desk.request("edit")
                    }
                    Choice {
                        text: "Approve & import"
                        primary: true
                        onClicked: desk.ask("commit", {
                            name: datasetName,
                            approved: true
                        }, "Apply reviewed policies to " + datasetName + "? Keep " + report.processed + " rows, quarantine " + report.quarantined + ", remove " + report.removed + " and omit " + (report.width - report.retainedColumns) + " columns. Original snapshot stays private.")
                    }
                }
            }
            Loader {
                width: parent.width
                visible: desk.active
                active: true
                source: "Adaptive.qml"
            }
            Tile {
                visible: d.step === "review" || (desk.active && [2, 3].includes(win.page))
                Line {
                    text: "Record audit    /    " + report.rows + " source    •    " + report.processed + " retained    •    " + report.removed + " removed    •    " + report.quarantined + " quarantined"
                }
                Caption {
                    text: "Exact repeats " + report.duplicates + " in " + report.groups + " groups   /   Key repeats " + report.keyDuplicates + " in " + report.keyGroups + " groups   /   After projection " + report.afterDuplicates + " repeats"
                }
                Caption {
                    text: "Missing cells " + report.missing + " → " + report.afterMissing + "   /   Complete rows " + report.complete + "   /   Incomplete " + report.incomplete + "   /   Invalid " + report.invalid
                }
                Caption {
                    text: "Missing fields per row (count → rows)    " + Object.entries(report.distribution || {}).map(pair=>pair.join(" → ")).join("     /     ") + "    •    Estimated row memory " + ((report.estimatedRowBytes||0)/1048576).toFixed(3)+" MiB"
                }
                Repeater {
                    model: desk.report.columns || []
                    Column {
                        required property var modelData
                        property var c: modelData
                        width: parent.width
                        spacing: 5
                        Rectangle {
                            width: parent.width
                            height: 1
                            color: theme.border
                        }
                        Line {
                            text: c.label + "   /   " + c.kind + " · " + c.role + " " + c.currency + "    •    " + c.complete + "% complete    •    " + c.missing + " missing"
                        }
                        Caption {
                            text: c.policy + "   /   " + c.changes + " replacements   " + c.example.join(" → ") + "   " + c.advice.join("   ·   ")
                            color: theme.secondary
                        }
                        Caption {
                            text: c.details || ""
                        }
                    }
                }
            }
        }
    }
}
