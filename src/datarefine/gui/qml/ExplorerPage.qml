import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Dialogs as Native

Item {
    id: view
    objectName: "dataset"
    property var batch: ({
            rows: []
        })
    property bool loading: false
    property bool started: false
    Shortcut {
        sequence: "Escape"
        enabled: view.visible && !!view.selected
        onActivated: view.selected = null
    }
    property int sortKey: 9
    property bool descending: false
    property int size: desktopPrefs.data.rows
    Shortcut { sequence:"Ctrl+F"; enabled:view.visible; onActivated:queryBox.forceActiveFocus() }
    property var filters: ({})
    property var selected: null
    property bool exporting: false
    property int written: 0
    property int exportingCount: 0
    property string message: ""
    property bool small: width < 760
    property var labels: ["Invoice", "Stock code", "Description", "Qty", "Unit price (GBP)", "Amount (GBP)", "Invoice date", "Country", "Classification", "Source row", "Quality"]
    property var flagLabels: ["Missing description", "Imputed description", "Exact duplicate", "Quantity outlier", "Price outlier", "Negative quantity", "Zero price", "Negative price", "Placeholder", "Administrative", "Zero quantity", "Cancellation prefix"]
    property var flagKeys: ["missing_description", "description_imputed", "is_exact_duplicate", "is_quantity_outlier", "is_price_outlier", "has_negative_quantity", "has_zero_price", "has_negative_price"]
    property var kinds: ["sale_candidate", "cancellation_candidate", "non_cancellation_negative_quantity", "zero_price_event", "negative_price_adjustment", "zero_quantity_event", "ambiguous_event"]
    property var hidden: []
    function fmt(n) {
        return Number(n).toLocaleString(Qt.locale("en_US"), "f", 0);
    }
    function flags(row) {
        return flagLabels.filter((v, i) => row.flags[i]).join("  ·  ");
    }
    function reload(step) {
        debounce.stop();
        selected = null;
        loading = true;
        explorer.query({
            filters: filters,
            sort: sortKey,
            descending: descending,
            size: size
        }, step);
    }
    function change(k, v) {
        let next = Object.assign({}, filters);
        if (v.length)
            next[k] = v;
        else
            delete next[k];
        filters = next;
        selected = null;
        explorer.invalidate();
        loading = true;
        debounce.restart();
    }
    function reset() {
        filters = {};
        sortKey = 9;
        descending = false;
        reload(0);
    }
    onVisibleChanged: if (visible && !started) {
        started = true;
        reload(0);
    }
    Timer {
        id: debounce
        interval: 400
        onTriggered: view.reload(0)
    }
    Timer {
        id: dismiss
        interval: 4500
        onTriggered: view.message = ""
    }
    Connections {
        target: explorer
        function onResult(value) {
            view.batch = value;
            view.loading = false;
            table.home();
            reveal.restart();
        }
        function onProgress(n) {
            view.written = n;
        }
        function onDone(text) {
            view.exporting = false;
            view.message = text;
            dismiss.restart();
        }
        function onConfirm() {
            overwrite.open();
        }
    }
    Native.FileDialog {
        id: save
        title: "Export current page · all approved columns · save outside project"
        currentFolder:desktopPrefs.directory
        fileMode: Native.FileDialog.SaveFile
        nameFilters: ["CSV files (*.csv)"]
        defaultSuffix: "csv"
        options: Native.FileDialog.DontConfirmOverwrite
        onAccepted: {
            view.written = 0;
            view.exportingCount = view.batch.rows.length;
            view.exporting = true;
            explorer.exportPage(selectedFile);
        }
    }
    Native.MessageDialog {
        id: overwrite
        title: "Replace CSV?"
        text: "Replace the selected CSV with this page of transactions?"
        buttons: Native.MessageDialog.Yes | Native.MessageDialog.No
        onButtonClicked: (button, role) => explorer.approve(button === Native.MessageDialog.Yes)
    }
    ColumnLayout {
        anchors.fill: parent
        spacing: 12
        RowLayout {
            Layout.fillWidth: true
            spacing: 12
            Badge {
                label: view.loading ? "Querying" : view.batch.error === "Invalid filters" ? "Check filters" : view.batch.error ? "Unavailable" : "Load verified"
                tone: view.loading ? theme.secondary : view.batch.error ? theme.warning : theme.success
            }
            Heading {
                font.pixelSize: 14
                Layout.fillWidth: true
                text: view.batch.total && !view.loading ? view.fmt(view.batch.matches) + " matches   /   " + view.fmt(view.batch.total) + " lines" : "Processed transactions"
            }
            Choice {
                text: "Reset"
                onClicked: view.reset()
            }
            Choice {
                text: view.exporting ? "Cancel " + view.written + "/" + view.exportingCount : "Export page ↓"
                primary: true
                enabled: view.exporting || (!view.loading && view.batch.rows.length > 0)
                onClicked: view.exporting ? explorer.cancel() : save.open()
            }
        }
        RowLayout {
            Layout.fillWidth: true
            spacing: 8
            SearchBox {
                id:queryBox; objectName: "search"
                Layout.fillWidth: true
                Layout.minimumWidth: 75
                placeholderText: view.small ? "Search…" : "Search invoice, stock code, description or country"
                text: view.filters.search || ""
                onTextEdited: view.change("search", text)
                onAccepted: view.reload(0)
            }
            Choice {
                id: toggle
                text: "Filters  " + (Object.keys(view.filters).length || "＋")
                checkable: true
            }
            Choice {
                text: "Columns"
                onClicked: columns.open()
                Popup {
                    id: columns
                    x: parent.width - width
                    y: 38
                    width: 208
                    height: Math.min(view.height - 100, 390)
                    padding: 10
                    background: Panel {}
                    contentItem: ListView {
                        clip: true
                        model: view.labels
                        ScrollBar.vertical: SlimBar {}
                        delegate: Choice {
                            required property int index
                            required property string modelData
                            width: ListView.view.width
                            height: 33
                            checked: !view.hidden.includes(index)
                            text: (checked ? "✓   " : "") + modelData
                            enabled: !checked || view.hidden.length < view.labels.length - 1
                            onClicked: view.hidden = checked ? view.hidden.concat([index]) : view.hidden.filter(i => i !== index)
                        }
                    }
                }
            }
        }
        FilterTray {
            Layout.fillWidth: true
            Layout.preferredHeight: toggle.checked ? Math.min(220, view.height * 0.39) : 0
            clip: true
            enabled: toggle.checked
            Behavior on Layout.preferredHeight {
                NumberAnimation {
                    duration: theme.duration
                    easing.type: theme.curve
                }
            }
        }
        Item {
            Layout.fillWidth: true
            Layout.fillHeight: true
            NumberAnimation on opacity {
                id: reveal
                running: false
                from: 0.35
                to: 1
                duration: theme.duration
            }
            TransactionGrid {
                id: table
                anchors.fill: parent
                visible: !view.loading && view.batch.rows.length > 0
            }
            Panel {
                anchors.fill: parent
                clip: true
                visible: view.loading
                Column {
                    x: 18
                    y: 16
                    width: parent.width - 36
                    spacing: 26
                    SequentialAnimation on opacity {
                        running: view.visible && view.loading && !theme.reduced
                        loops: Animation.Infinite
                        NumberAnimation {
                            to: 0.4
                            duration: 600
                        }
                        NumberAnimation {
                            to: 1
                            duration: 600
                        }
                    }
                    Repeater {
                        model: Math.ceil(parent.parent.height / 40)
                        Row {
                            width: parent.width
                            spacing: 16
                            Repeater {
                                model: [0.12, 0.14, 0.28, 0.10, 0.13, 0.11]
                                Rectangle {
                                    required property real modelData
                                    width: (parent.width - 80) * modelData
                                    height: 14
                                    radius: 5
                                    color: theme.border
                                }
                            }
                        }
                    }
                }
            }
            Notice {
                anchors.fill: parent
                visible: !view.loading && !view.batch.rows.length
                title: view.batch.error || "No matching transactions"
                detail: view.batch.error === "Invalid filters" ? "Use valid dates in YYYY-MM-DD order." : view.batch.error ? "Check database and reports, then refresh." : "Try a shorter search or reset filters."
            }
        }
        RowLayout {
            Layout.fillWidth: true
            Repeater {
                model: [25, 50, 100]
                Choice {
                    required property int modelData
                    text: String(modelData)
                    checked: view.size === modelData
                    onClicked: {
                        view.size = modelData;
                        view.reload(0);
                    }
                }
            }
            Heading {
                Layout.fillWidth: true
                horizontalAlignment: Text.AlignHCenter
                font.pixelSize: 13
                color: theme.muted
                text: view.batch.matches && !view.loading ? "Page " + view.fmt(view.batch.number) + " / " + view.fmt(Math.ceil(view.batch.matches / view.size)) : ""
            }
            Choice {
                text: "‹  Prev"
                enabled: !view.loading && view.batch.number > 1
                onClicked: view.reload(-1)
            }
            Choice {
                text: "Next  ›"
                enabled: !view.loading && view.batch.number * view.size < view.batch.matches
                onClicked: view.reload(1)
            }
        }
    }
    LineDetails {
        anchors.right: parent.right
        height: parent.height
    }
    Panel {
        anchors.horizontalCenter: parent.horizontalCenter
        y: parent.height - height - 48
        width: notify.implicitWidth + 40
        height: 46
        opacity: view.message ? 1 : 0
        border.color: theme.primary
        Behavior on opacity {
            NumberAnimation {
                duration: theme.duration
            }
        }
        Heading {
            id: notify
            anchors.centerIn: parent
            font.pixelSize: 14
            text: view.message
        }
    }
}
