import QtQuick
import QtQuick.Layouts
import QtQuick.Controls
import QtQuick.Dialogs as Native

Item {
    id: page
    objectName: "businessPage"
    property int route: 0
    property int tab: 0
    property int metric: 0
    property int limit: 10
    property int sortKey: 0
    property bool descending: false
    property int offset: 0
    property int selected: -1
    property int serial: 0
    property var snapshot: null
    property var modelView: null
    property string payload: ""
    property string error: ""
    property string query: ""
    property bool loading: false
    property bool writing: false
    property string message: ""
    readonly property bool refreshing: loading && !!snapshot
    readonly property bool compact: width < 790
    readonly property bool ranking: (route === 1 || route === 3) && tab === 0
    readonly property bool ranked: ranking || (route === 1 && tab === 2)
    function refresh() {
        if (loading)
            return;
        loading = true;
        analytics.refresh();
    }
    function reset() {
        tab = 0;
        metric = 0;
        limit = 10;
        change(0);
    }
    function change(which) {
        search.stop();
        message = "";
        tab = which;
        query = "";
        field.text = "";
        offset = 0;
        scroll.contentY = 0;
        sortKey = route === 0 ? 0 : 1;
        descending = route !== 0;
        if (ranking)
            sortKey = [1, 3, 2][metric];
        applyView(true);
    }
    function applyView(redraw) {
        if (!snapshot)
            return;
        const next = analytics.view(route, tab, metric, limit, query, sortKey, descending, offset);
        if (!next.chart)
            return;
        selected = -1;
        modelView = next;
        if (redraw)
            draw();
    }
    function draw(resetZoom=false) {
        if (!modelView)
            return;
        serial++;
        const chart = Object.assign({}, modelView.chart, {
            serial: serial,
            reset: resetZoom,
            business: true,
            people: route === 2 && tab === 0
        });
        payload = (win.reduced ? "0" : "1") + encodeURIComponent(JSON.stringify(chart));
    }
    function navigate() {
        if (win.page < 5 || win.page > 8)
            return;
        route = win.page - 5;
        reset();
        if (!snapshot && !loading)
            refresh();
    }
    Connections {
        target: win
        function onPageChanged() {
            page.navigate();
        }
        function onReducedChanged() {
            if (page.visible)
                page.draw();
        }
    }
    Connections {
        target: analytics
        function onResult(snapshot, reason) {
            page.error = reason;
            page.loading = false;
            if (reason)
                return;
            page.snapshot = snapshot;
            page.offset = 0;
            page.applyView(true);
        }
        function onConfirm() {
            confirm.open();
        }
        function onDone(status) {
            page.writing = false;
            page.message = status;
            hide.restart();
        }
    }
    Timer {
        id: hide
        interval: 4000
        onTriggered: page.message = ""
    }
    Timer {
        id: search
        interval: 155
        onTriggered: {
            page.query = field.text;
            page.offset = 0;
            page.applyView(false);
        }
    }
    Native.FileDialog {
        id: save
        title: "Export current aggregate page outside the project"
        currentFolder:desktopPrefs.directory
        fileMode: Native.FileDialog.SaveFile
        defaultSuffix: "csv"
        nameFilters: ["CSV files (*.csv)"]
        options: Native.FileDialog.DontConfirmOverwrite
        onAccepted: {
            page.writing = true;
            analytics.save(selectedFile);
        }
    }
    Native.MessageDialog {
        id: confirm
        title: "Replace CSV?"
        text: "Replace the selected CSV with the current aggregate page?"
        buttons: Native.MessageDialog.Yes | Native.MessageDialog.No
        onButtonClicked: (button, role) => analytics.approve(button === Native.MessageDialog.Yes)
    }
    ColumnLayout {
        anchors.fill: parent
        spacing: 10
        RowLayout {
            Layout.fillWidth: true
            Badge {
                label: page.refreshing ? "Refreshing" : page.loading ? "Checking reports" : page.error ? page.snapshot ? "Stale · previous results" : "Unavailable" : "Verified"
                tone: page.error ? theme.warning : page.loading ? theme.secondary : theme.success
            }
            Heading {
                Layout.fillWidth: true
                font.pixelSize: 12
                horizontalAlignment: Text.AlignRight
                color: page.error ? theme.warning : theme.muted
                text: (page.error ? page.error + "   /   " : "") + (page.snapshot ? (page.compact ? "" : "Data " + page.snapshot.dataset + "   /   Load " + page.snapshot.load + "   /   ") + "Analysis " + page.snapshot.identity + "   /   Refreshed " + page.snapshot.stamp : "Local SQL aggregates")
            }
        }
        Item {
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            Skeleton {
                anchors.fill: parent
                visible: page.loading && !page.snapshot
            }
            Notice {
                anchors.fill: parent
                visible: !page.snapshot && !page.loading && !!page.error
                title: page.error
                detail: "Check the SQL reports and their manifest, then refresh."
            }
            Flickable {
                id: scroll
                objectName: "businessScroll"
                anchors.fill: parent
                clip: true
                visible: !!page.modelView
                boundsBehavior: Flickable.StopAtBounds
                contentHeight: body.height + 18
                ScrollBar.vertical: SlimBar {}
                Column {
                    id: body
                    width: scroll.width - 12
                    spacing: 12
                    Grid {
                        objectName: "businessCards"
                        width: parent.width
                        columns: page.compact ? 2 : 3
                        spacing: 10
                        Repeater {
                            model: page.snapshot?.cards[page.route] || []
                            Loader {
                                id: slot
                                required property int index
                                required property var modelData
                                property var entry: modelData
                                width: (parent.width + 10) / parent.columns - 10
                                height: page.compact ? 69 : 78
                                sourceComponent: entry[2] === "text" ? word : figure
                                Component {
                                    id: figure
                                    Kpi {
                                        position: slot.index
                                        caption: slot.entry[0]
                                        amount: slot.entry[1]
                                        hint: slot.entry[3]
                                        percent: slot.entry[2] === "pct"
                                        exact: slot.entry[2] === "money"
                                        monetary: false
                                    }
                                }
                                Component {
                                    id: word
                                    Panel {
                                        Column {
                                            x: 16
                                            width: parent.width - 32
                                            anchors.verticalCenter: parent.verticalCenter
                                            spacing: 6
                                            Heading {
                                                text: slot.entry[0]
                                                font.pixelSize: 13
                                                color: theme.muted
                                            }
                                            Heading {
                                                text: slot.entry[1]
                                                font.pixelSize: 24
                                                width: parent.width
                                                fontSizeMode: Text.HorizontalFit
                                                minimumPixelSize: 14
                                                color: theme.secondary
                                            }
                                        }
                                        HoverHandler {
                                            id: wordHover
                                        }
                                        ToolTip.visible: wordHover.hovered
                                        ToolTip.text: slot.entry[3]
                                    }
                                }
                            }
                        }
                    }
                    Panel {
                        width: parent.width
                        height: chartColumn.height + 24
                        Column {
                            id: chartColumn
                            x: 14
                            y: 12
                            width: parent.width - 28
                            spacing: 8
                            RowLayout {
                                width: parent.width
                                Repeater {
                                    model: page.snapshot?.tabs[page.route] || []
                                    Choice {
                                        required property int index
                                        required property string modelData
                                        text: modelData
                                        checked: page.tab === index
                                        onClicked: page.change(index)
                                    }
                                }
                                Item {
                                    Layout.fillWidth: true
                                }
                                Choice {
                                    visible: page.route === 0 && page.tab !== 2 || page.route === 1 && page.tab === 1
                                    text: "Reset zoom"
                                    onClicked: page.draw(true)
                                }
                            }
                            RowLayout {
                                visible: page.ranked
                                width: parent.width
                                Repeater {
                                    model: ["Gross", "Net", "Cancellation"]
                                    Choice {
                                        required property int index
                                        required property string modelData
                                        visible: page.ranking
                                        text: modelData
                                        checked: page.metric === index
                                        onClicked: {
                                            page.metric = index;
                                            page.change(0);
                                        }
                                    }
                                }
                                Item {
                                    Layout.fillWidth: true
                                }
                                Repeater {
                                    model: [5, 10, 20]
                                    Choice {
                                        required property int modelData
                                        text: "Top " + modelData
                                        checked: page.limit === modelData
                                        onClicked: {
                                            page.limit = modelData;
                                            page.applyView(true);
                                        }
                                    }
                                }
                            }
                            Loader {
                                width: parent.width
                                height: page.ranked && page.limit >= 10 ? 326 : 270
                                active: !!page.payload
                                source: "ProfilePlot.qml"
                                onLoaded: {
                                    item.objectName = "businessPlot";
                                    item.source = Qt.binding(() => page.payload);
                                }
                            }
                            Heading {
                                width: parent.width
                                wrapMode: Text.Wrap
                                color: theme.muted
                                font.pixelSize: 13
                                text: page.modelView?.chart.note || ""
                            }
                        }
                    }
                    Heading {
                        text: page.snapshot?.caveat || ""
                        width: parent.width
                        wrapMode: Text.Wrap
                        font.pixelSize: 13
                        color: theme.muted
                    }
                    Heading {
                        visible: page.route === 2
                        width: parent.width
                        wrapMode: Text.Wrap
                        font.pixelSize: 13
                        color: theme.secondary
                        text: "Missing IDs stay null. Pseudonymization allows linkage and does not provide anonymity. Only customer groups are shown."
                    }
                    Heading {
                        width: parent.width
                        font.pixelSize: 17
                        text: ["Monthly performance", "Product details", "Customer groups", "All markets"][page.route] + "    /    " + (page.modelView?.total || 0) + " results"
                    }
                    RowLayout {
                        width: parent.width
                        SearchBox {
                            id: field
                            objectName: "businessSearch"
                            Layout.fillWidth: true
                            placeholderText: ["Find month · YYYY-MM", "Search code or description", "Find group", "Find country"][page.route]
                            onTextEdited: search.restart()
                        }
                        Choice {
                            text: "Previous"
                            enabled: page.offset > 0
                            onClicked: {
                                page.offset--;
                                page.applyView(false);
                            }
                        }
                        Heading {
                            font.pixelSize: 13
                            text: (page.offset + 1) + " / " + Math.max(1, Math.ceil((page.modelView?.total || 0) / (page.modelView?.pageSize || 1)))
                        }
                        Choice {
                            text: "Next"
                            enabled: (page.offset + 1) * page.modelView?.pageSize < page.modelView?.total
                            onClicked: {
                                page.offset++;
                                page.applyView(false);
                            }
                        }
                        Choice {
                            text: page.writing ? "Cancel" : "Export CSV"
                            primary: true
                            enabled: page.writing || (!page.error && !page.loading && !!page.modelView?.total && !search.running)
                            onClicked: page.writing ? analytics.cancel() : save.open()
                        }
                    }
                    Heading {
                        text: page.message || "Search and header sorting affect the table only. Export saves this page (up to 25 rows). Select a row for details."
                        color: page.message ? theme.secondary : theme.muted
                        font.pixelSize: 12
                        width: parent.width
                        wrapMode: Text.Wrap
                    }
                    Panel {
                        width: parent.width
                        height: summary.height + 26
                        visible: page.selected >= 0
                        clip: true
                        border.color: theme.primary
                        Heading {
                            id: summary
                            x: 14
                            y: 13
                            width: parent.width - 28
                            text: page.modelView?.details[page.selected] || ""
                            wrapMode: Text.Wrap
                            font.pixelSize: 14
                        }
                    }
                    Notice {
                        width: parent.width
                        visible: !page.modelView?.total
                        height: 120
                        title: "No matching rows"
                        detail: "Clear the table search to restore the full list."
                    }
                    BusinessTable {
                        width: parent.width
                        visible: !!page.modelView?.total
                    }
                    Heading {
                        visible: page.route === 0
                        font.pixelSize: 17
                        text: "Duplicate sensitivity   /   " + Number(page.snapshot?.duplicates || 0).toLocaleString(Qt.locale("en_US"), "f", 0) + " flagged lines"
                    }
                    ProfileTable {
                        visible: page.route === 0
                        width: parent.width
                        headers: ["GBP", "Actual · flag", "Simulated exclusion", "Change"]
                        contentRows: page.snapshot?.compare || []
                    }
                }
            }
        }
    }
}
