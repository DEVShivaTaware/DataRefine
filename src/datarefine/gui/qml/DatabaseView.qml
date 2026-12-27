import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ColumnLayout {
    id: db
    objectName: "databaseView"
    property int tab: 0
    property int table: 3
    property int query: 0
    property int section: 0
    property int number: 0
    property bool descending: false
    property string term: ""
    property string filter: ""
    property var info: desk.state
    property var tables: info?.tables || []
    property var item: tables[table]
    property var current: info?.queries[query]
    property bool valid: !!info && !info.stale && !desk.outdated
    property alias pane: loader.item
    function reset() {
        desk.output = null;
        number = 0;
        section = 0;
        tab = 0;
    }
    function browse(n) {
        number = n;
        desk.request("rows", {
            table: item.name,
            term: term,
            reverse: descending,
            page: n
        });
    }
    function execute() {
        desk.request("sql", {
            key: current.key
        });
    }
    function size(bytes) {
        return bytes < 1048576 ? (bytes / 1024).toFixed(1) + " KiB" : (bytes / 1048576).toFixed(2) + " MiB";
    }
    function clear() {
        desk.output = null;
        desk.message = "";
    }
    onTabChanged: {
        clear();
        section = 0;
    }
    onTableChanged: {
        clear();
        section = 0;
        term = "";
        descending = false;
    }
    onQueryChanged: clear()
    spacing: 10
    Flow {
        Layout.fillWidth: true
        spacing: 6
        Repeater {
            model: ["Overview", "Tables", "Relationships", "SQL workspace", "Reconciliation"]
            Choice {
                text: modelData
                checked: index === db.tab
                enabled: !desk.running
                onClicked: db.tab = index
            }
        }
    }
    Loader {
        id: loader
        Layout.fillHeight: true
        Layout.fillWidth: true
        active: !!db.info
        sourceComponent: [overview, tablesPanel, schema, workspace, reconcile][db.tab]
    }
    component Note: Heading {
        Layout.fillWidth: true
        wrapMode: Text.Wrap
        font.pixelSize: 13
        color: theme.muted
    }
    component Cards: GridLayout {
        Layout.fillWidth: true
        property var stats: []
        columns: db.width > 850 ? 3 : 2
        columnSpacing: 10
        rowSpacing: 10
        Repeater {
            model: parent.stats
            Panel {
                Layout.fillWidth: true
                Layout.preferredHeight: 76
                Layout.preferredWidth: 200
                Column {
                    x: 14
                    y: 11
                    spacing: 3
                    width: parent.width - 28
                    Heading {
                        width: parent.width
                        text: modelData[0]
                        color: theme.muted
                        font.pixelSize: 13
                    }
                    Heading {
                        width: parent.width
                        text: modelData[1]
                        color: theme.secondary
                        font.pixelSize: 21
                    }
                }
                NumberAnimation on opacity {
                    from: .25
                    to: 1
                    duration: theme.duration
                }
            }
        }
    }
    Component {
        id: overview
        Flickable {
            clip: true
            contentHeight: summary.height
            ScrollBar.vertical: SlimBar {}
            ColumnLayout {
                id: summary
                width: parent.width - 10
                spacing: 12
                Note {
                    text: "Connected at " + db.info.time + "   /   " + db.info.name + "   /   " + db.info.schema + "    •    Snapshot retained until refresh"
                    color: theme.success
                }
                Cards {
                    stats: [["PostgreSQL", db.info.version], ["Database size", db.size(db.info.size)], ["Approved tables", db.tables.length], ["Indexes", db.info.indexes], ["Constraints", db.info.constraints], ["Foreign keys", db.info.edges.length]]
                }
                Panel {
                    Layout.fillWidth: true
                    Layout.preferredHeight: 272
                    ColumnLayout {
                        anchors.fill: parent
                        anchors.margins: 16
                        spacing: 10
                        RowLayout {
                            Heading {
                                text: "Storage by table"
                                Layout.fillWidth: true
                                font.pixelSize: 17
                            }
                            Note {
                                text: "Table + TOAST"
                                color: theme.primary
                                Layout.fillWidth: false
                            }
                            Note {
                                text: "Indexes"
                                color: theme.secondary
                                Layout.fillWidth: false
                            }
                        }
                        Repeater {
                            model: db.tables
                            RowLayout {
                                Layout.fillWidth: true
                                Choice {
                                    text: modelData.name
                                    Layout.preferredWidth: 158
                                    onClicked: {
                                        db.table = index;
                                        db.tab = 1;
                                    }
                                }
                                Rectangle {
                                    id: track
                                    Layout.fillWidth: true
                                    implicitHeight: 10
                                    radius: 4
                                    color: theme.border
                                    property real factor: width / Math.max(1, ...db.tables.map(t => t.total))
                                    Row {
                                        Rectangle {
                                            height: 10
                                            width: modelData.heap * track.factor
                                            color: theme.primary
                                        }
                                        Rectangle {
                                            height: 10
                                            width: modelData.indexBytes * track.factor
                                            color: theme.secondary
                                        }
                                    }
                                    HoverHandler {
                                        id: hover
                                    }
                                    ToolTip.visible: hover.hovered
                                    ToolTip.text: db.size(modelData.heap) + " + " + db.size(modelData.indexBytes)
                                }
                                Heading {
                                    text: db.size(modelData.total)
                                    font.pixelSize: 13
                                    Layout.preferredWidth: 105
                                    horizontalAlignment: Text.AlignRight
                                }
                            }
                        }
                    }
                }
                Note {
                    text: "Latest successful load    " + db.info.load
                }
                Note {
                    text: db.info.stale ? "No matching verified dataset. Querying disabled." : "Processed SHA-256    " + db.info.dataset
                    wrapMode: Text.WrapAnywhere
                }
            }
        }
    }
    Component {
        id: reconcile
        Flickable {
            clip: true
            contentHeight: recon.height
            ScrollBar.vertical: SlimBar {}
            ColumnLayout {
                id: recon
                width: parent.width - 12
                spacing: 16
                Heading {
                    text: db.valid ? "Load matches verified reconciliation" : "Reconciliation unavailable"
                    color: db.valid ? theme.success : theme.warning
                }
                Note {
                    text: "Historical audit matched to PostgreSQL load metadata • checked " + db.info.time + ". No live recount."
                }
                Cards {
                    stats: db.valid ? db.info.facts : []
                }
                Note {
                    text: "Latest successful load    " + db.info.load
                }
                Note {
                    text: "Processing run    " + (db.info.processing || "Unavailable")
                }
                Note {
                    text: "Verified pipeline    " + (db.info.verified || "Unavailable")
                }
                Note {
                    text: "Processed SHA-256    " + (db.info.dataset || "Unavailable")
                    wrapMode: Text.WrapAnywhere
                }
                Note {
                    text: "Signed value includes every retained line. Candidate sales and cancellations are analytical classifications, not audited revenue."
                }
            }
        }
    }
    Component {
        id: tablesPanel
        ColumnLayout {
            spacing: 9
            SearchBox {
                Layout.fillWidth: true
                text: db.filter
                placeholderText: "Find an application table"
                onTextEdited: db.filter = text
            }
            Flow {
                Layout.fillWidth: true
                spacing: 4
                Repeater {
                    model: db.tables
                    Choice {
                        text: modelData.name
                        visible: text.includes(db.filter.toLowerCase())
                        checked: index === db.table
                        enabled: !desk.running
                        onClicked: db.table = index
                    }
                }
                Heading {
                    visible: !db.tables.some(t => t.name.includes(db.filter.toLowerCase()))
                    text: "No matching tables"
                    font.pixelSize: 14
                }
            }
            Heading {
                text: db.item.name + "    /    " + db.item.note
                Layout.fillWidth: true
                font.pixelSize: 16
            }
            Note {
                text: db.item.fields.length + " columns    •    " + (db.item.verified || "—") + " rows at verification    •    " + (db.item.estimate < 0 ? "No estimate" : db.item.estimate + " estimated now") + "\nTable " + db.size(db.item.heap) + "     Indexes " + db.size(db.item.indexBytes) + "     Total " + db.size(db.item.total)
            }
            RowLayout {
                Repeater {
                    model: ["Columns", "Indexes  " + db.item.indexes.length, "Constraints  " + db.item.constraints.length, "Preview"]
                    Choice {
                        text: modelData
                        enabled: !desk.running
                        checked: db.section === index
                        onClicked: {
                            db.section = index;
                            if (index === 3 && db.item.public && db.valid)
                                db.browse(0);
                        }
                    }
                }
            }
            Loader {
                Layout.fillHeight: true
                Layout.fillWidth: true
                sourceComponent: db.section === 3 ? preview : definitions
            }
        }
    }
    Component {
        id: definitions
        ListView {
            clip: true
            spacing: 4
            reuseItems: true
            ScrollBar.vertical: SlimBar {}
            model: db.section === 0 ? db.item.fields.map(f => (f.key || "    ") + "    " + f.name + "     /     " + f.kind + "     /     " + (f.nullable ? "Nullable" : "Required")) : db.section === 1 ? db.item.indexes : db.item.constraints
            delegate: Panel {
                width: ListView.view.width - 12
                height: line.implicitHeight + 22
                Heading {
                    id: line
                    x: 12
                    y: 11
                    width: parent.width - 24
                    wrapMode: Text.Wrap
                    text: modelData
                    font.pixelSize: 13
                    font.family: "Consolas"
                    color: index === 0 ? theme.secondary : theme.ink
                }
            }
        }
    }
    Component {
        id: preview
        ColumnLayout {
            Note {
                visible: !db.item.public || !db.valid
                text: db.valid ? "Summary only • protected values are excluded. Verified rows   " + db.item.verified : "Revalidate the current database load before preview."
            }
            RowLayout {
                visible: db.item.public && db.valid
                enabled: !desk.running
                SearchBox {
                    Layout.fillWidth: true
                    placeholderText: "Filter visible fields  /  GBP"
                    maximumLength: 64
                    text: db.term
                    onTextEdited: {
                        db.term = text;
                        db.clear();
                    }
                    onAccepted: db.browse(0)
                }
                Choice {
                    text: "Apply"
                    onClicked: db.browse(0)
                }
                Choice {
                    text: db.descending ? "Key ↓" : "Key ↑"
                    onClicked: {
                        db.descending = !db.descending;
                        db.browse(0);
                    }
                }
                Choice {
                    text: "Prev"
                    enabled: db.number > 0
                    onClicked: db.browse(db.number - 1)
                }
                Heading {
                    text: db.number + 1
                    font.pixelSize: 14
                }
                Choice {
                    text: "Next"
                    enabled: !!desk.output?.more
                    onClicked: db.browse(db.number + 1)
                }
            }
            DeskGrid {
                visible: db.item.public && db.valid
                Layout.fillWidth: true
                Layout.fillHeight: true
            }
            Item {
                visible: !db.item.public || !db.valid
                Layout.fillHeight: true
            }
        }
    }
    Component {
        id: schema
        Relations {}
    }
    Component {
        id: workspace
        ColumnLayout {
            id: sql
            property bool showCode: !desk.output
            spacing: 8
            Flow {
                Layout.fillWidth: true
                spacing: 4
                Repeater {
                    model: db.info.queries
                    Choice {
                        text: modelData.title
                        checked: db.query === index
                        enabled: !desk.running
                        onClicked: {
                            db.query = index;
                            sql.showCode = true;
                        }
                    }
                }
            }
            Note {
                text: db.current.question + "   " + db.current.sql.split("\n")[0].slice(3)
                color: theme.ink
            }
            Note {
                text: "GBP   •   Net = gross candidate sales less cancellations. AOV = gross / qualifying invoices. Analytical values only. Verified CSV snapshots in Reports."
            }
            Flow {
                Layout.fillWidth: true
                spacing: 5
                Choice {
                    text: "Execute"
                    primary: true
                    enabled: db.valid && !desk.running
                    onClicked: {
                        sql.showCode = false;
                        db.execute();
                    }
                }
                Choice {
                    text: "SQL"
                    checked: sql.showCode
                    onClicked: sql.showCode = true
                }
                Choice {
                    text: "Results  " + (desk.output?.rows?.length || 0) + (desk.output?.more ? " (capped)" : "")
                    enabled: !!desk.output
                    checked: !sql.showCode
                    onClicked: sql.showCode = false
                }
                Choice {
                    text: "Export rows"
                    enabled: !!desk.output?.rows?.length && !desk.running
                    onClicked: desk.exportFile("csv")
                }
            }
            Panel {
                visible: sql.showCode
                Layout.fillHeight: true
                Layout.fillWidth: true
                Flickable {
                    anchors.fill: parent
                    anchors.margins: 12
                    clip: true
                    contentHeight: code.height
                    ScrollBar.vertical: SlimBar {}
                    TextEdit {
                        id: code
                        readOnly: true
                        selectByMouse: true
                        textFormat: TextEdit.PlainText
                        color: theme.secondary
                        font.family: "Consolas"
                        font.pixelSize: 14
                        text: db.current.sql
                        width: parent.width - 15
                        wrapMode: TextEdit.Wrap
                    }
                }
            }
            DeskGrid {
                visible: !sql.showCode && !!desk.output
                Layout.fillWidth: true
                Layout.fillHeight: true
            }
            Notice {
                Layout.fillHeight: true
                Layout.fillWidth: true
                visible: !sql.showCode && !desk.output
                title: desk.running ? "Executing approved query…" : "No result"
                detail: "Read-only   /   20 s statement timeout   /   First 100 rows"
            }
        }
    }
}
