import QtQuick
import QtQuick.Controls
import QtQuick.Controls.Basic as Basic
import QtQuick.Layouts

Column {
    id: page
    objectName: "adaptive"
    property var v: desk.v
    property var r: v.profile || ({})
    property var cols: (r.columns || []).filter(c => !["Sensitive", "Excluded"].includes(c.role))
    property var names: cols.map(c => c.label)
    property var spec: v.spec || ({})
    property var batch: desk.d.query
    property int serial: 0
    property bool plotting: win.page === 0 || win.page === 2
    property bool browsing: win.page === 1 || win.page === 9
    property string payload: ""
    function render() {
        if (v.chart)
            payload = (theme.reduced ? "0" : "1") + encodeURIComponent(JSON.stringify(Object.assign({}, v.chart, {
                serial: ++serial
            })));
    }
    function query(last) {
        if (cols.length)
            desk.request("query", {
                index: r.columns.findIndex(c => c.field === cols[Math.max(0, field.currentIndex)].field),
                mode: win.page === 1 ? "Rows" : template.currentText,
                last: last
            });
    }
    function draw(save) {
        desk.request(save ? "save" : "chart", {
            mode: mode.currentText,
            x: xAxis.currentIndex,
            y: yAxis.currentIndex,
            group: group.currentText,
            agg: agg.currentText,
            filter: filter.text
        });
    }
    Component.onCompleted: {
        render();
        if (browsing)
            query(0);
    }
    Connections {
        target: theme
        function onReducedChanged() {
            page.render();
        }
    }
    Connections {
        target: win
        function onPageChanged() {
            if (page.browsing && !desk.d.busy)
                page.query(0);
        }
    }
    property string generation: v.active || ""
    property string plotData: generation+JSON.stringify(v.chart) || ""
    onPlotDataChanged: render()
    onGenerationChanged: if (browsing && generation)
        Qt.callLater(() => page.query(0))
    spacing: 12
    component Line: Heading {
        width: parent.width
        font.pixelSize: 14
        wrapMode: Text.WrapAnywhere
        elide: Text.ElideNone
    }
    component Pick: Basic.ComboBox {
        Accessible.name:displayText
        implicitWidth: 145
        implicitHeight: 36
        background: Rectangle {
            color: theme.surface
            radius: 7
            border.color: theme.border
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
    Line {
        text: win.pages[win.page] + "    /    " + (v.format || "").toUpperCase() + "     •     Verified " + (v.updated || "").slice(0, 19) + " UTC     /     " + generation.slice(0, 12)
        color: theme.muted
    }
    Grid {
        width: parent.width
        columns: width > 740 ? 4 : 2
        spacing: 10
        Repeater {
            model: [["Source rows", r.rows], ["Processed rows", r.processed], ["Missing cells", r.missing], ["Exact repeats", r.duplicates]]
            Panel {
                required property var modelData
                width: (parent.width - (parent.columns - 1) * 10) / parent.columns
                height: 88
                Heading {
                    x: 14
                    y: 12
                    text: modelData[0]
                    color: theme.muted
                    font.pixelSize: 13
                }
                Heading {
                    x: 14
                    y: 37
                    text: Number(modelData[1]).toLocaleString(Qt.locale("en_US"), "f", 0)
                    font.pixelSize: 23
                }
            }
        }
    }
    Flow {
        width: parent.width
        spacing: 6
        visible: win.page < 5
        Choice {
            text: "Profile"
            onClicked: win.page = 2
        }
        Choice {
            text: "Audit"
            onClicked: win.page = 3
        }
        Choice {
            text: "Reprocess"
            onClicked: desk.ask("refresh", {}, "Reapply approved transformations to the current file and publish a new verified generation?")
        }
        Choice {
            visible: v.format === "csv"
            text: desk.d.watch ? "Stop watching" : "Watch CSV"
            onClicked: if (desk.d.watch)
                tables.watch(false)
            else
                desk.ask("watch", {}, "Watch the selected local CSV this session? Each stable change reapplies the approved policies, including any removals. Incompatible input retains the prior generation.")
        }
    }
    Panel {
        visible: page.plotting
        width: parent.width
        height: plotBody.height + 28
        Column {
            id: plotBody
            x: 14
            y: 14
            width: parent.width - 28
            spacing: 8
            Line {
                text: "Chart workspace    /    Chart  ·  X  ·  Y  ·  Aggregate  ·  Date group"
                font.pixelSize: 16
            }
            Flow {
                width: parent.width
                spacing: 6
                Pick {
                    id: mode
                    model: ["Missing", "Duplicates", "Cleaning", "Histogram", "Box plot", "Frequency", "Timeline", "Scatter", "Correlation"]
                    currentIndex: Math.max(0, model.indexOf(page.spec.mode))
                }
                Pick {
                    id: xAxis
                    model: page.names
                    currentIndex: page.spec.x || 0
                }
                Pick {
                    id: yAxis
                    model: page.names
                    currentIndex: page.spec.y || 0
                }
                Pick {
                    id: agg
                    model: ["Count", "Sum", "Mean"]
                    currentIndex: Math.max(0, model.indexOf(page.spec.agg))
                }
                Pick {
                    id: group
                    model: ["Month", "Day", "Year"]
                    currentIndex: Math.max(0, model.indexOf(page.spec.group))
                }
                TextField {
                    id: filter
                    width: 145
                    height: 35
                    maximumLength: 80
                    text: page.spec.filter || ""
                    color:theme.ink
                    placeholderTextColor:theme.muted
                    background: Rectangle {color:theme.background; radius:6; border.color:theme.border}
                    placeholderText: "Exact X (optional)"
                }
                Choice {
                    primary: true
                    text: "Draw"
                    onClicked: page.draw(false)
                }
                Choice {
                    text: "Save chart"
                    onClicked: page.draw(true)
                }
            }
            Line {
                text: (page.spec.mode || "Missing") + "   •   " + (page.v.chart?.note || "")
                color: theme.secondary
            }
            ProfilePlot {
                objectName: "tablePlot"
                opacity: title==="Profile "+page.serial ? 1 : 0
                Behavior on opacity { NumberAnimation { duration:theme.hover } }
                width: parent.width
                height: 270
                source: page.payload
            }
        }
    }
    Line {
        visible: win.business || win.page > 10
        text: "Unavailable for this profile. Use Overview or Data Profiling to explore confirmed generic columns."
        color: theme.warning
    }
    Column {
        width: parent.width
        visible: page.browsing
        spacing: 9
        Line {
            visible: win.page === 9
            text: "PostgreSQL    /    Read only     •     " + cols.map(c => c.field + " → " + c.label + " (" + c.kind + ")").join("    ")
        }
        Flow {
            width: parent.width
            spacing: 8
            Pick {
                id: field
                visible: win.page === 9
                model: page.names
            }
            Pick {
                id: template
                visible: win.page === 9
                model: ["Rows", "Counts", "Summary", "Frequency", "Monthly"]
            }
            Choice {
                text: "Run"
                primary: true
                onClicked: page.query(0)
            }
            Choice {
                text: "Next 25"
                enabled: batch.last > 0 && batch.rows?.length === 25
                onClicked: page.query(batch.last)
            }
        }
        Flickable {
            width: parent.width
            height: ((batch.rows || []).length + 1) * 35 + 16
            clip: true
            contentWidth: (batch.headers || []).length * 170
            ScrollBar.horizontal: SlimBar {}
            Column {
                Repeater {
                    model: [batch.headers || []].concat(batch.rows || [])
                    Row {
                        required property var modelData
                        required property int index
                        property bool header: index === 0
                        Repeater {
                            model: parent.modelData
                            Heading {
                                required property var modelData
                                text: modelData
                                width: 170
                                height: 35
                                font.pixelSize: 14
                                color: parent.header ? theme.secondary : theme.ink
                            }
                        }
                    }
                }
            }
        }
    }
    Column {
        visible: win.page === 10 || win.page === 4
        width: parent.width
        spacing: 10
        Line {
            text: "Published    /    " + (v.manifest?.change || "") + "    •    " + (r.retainedColumns || 0) + " visible fields    /    Prior version " + (v.previous || "None")
        }
        Line {
            text: "Measured processing intervals    /    " + Object.entries(r.timing || {}).map(([k, v]) => k + " " + v.toFixed(3) + " s").join("    ·    ")
        }
        Line {
            text: "Verified files    /    SHA-256"
            color: theme.secondary
        }
        Repeater {
            model: Object.entries(v.manifest?.files || {})
            Line {
                required property var modelData
                text: modelData.join("    •    ")
                color: theme.muted
            }
        }
    }
}
