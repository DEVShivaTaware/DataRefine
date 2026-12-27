import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Item {
    id: page
    objectName: "profilePage"
    property var snapshot: null
    property bool loading: false
    property string error: ""
    property int section: 0
    property int tab: 0
    property int column: 0
    property int histogramScale: 0
    property int serial: 0
    property bool compact: width < 780
    property string payload: ""
    property var labels: ["Overview", "Missing values", "Duplicates", "Distributions", "Outliers", "Columns", "Time", "Quality"]
    property var views: snapshot ? snapshot.sections[section] : []
    readonly property var selected: snapshot ? snapshot.columns[column] : null
    property var current: section === 5 ? selected?.chart : views[tab]
    property var cards: snapshot ? snapshot.cards[section] : []
    property var titles: [["Raw lines", "Source columns", "Missing customer ID", "Missing description", "Exact repeats", "Quantity outliers", "Price outliers", "Countries"], ["Blank cells", "Lines with blanks", "Multiple blanks", "Complete lines"], ["Exact repeats", "First or unique", "Repeated pairs", "Lines in pairs"], [], ["Quantity flags", "Quantity rate", "Price flags", "Price rate"], [], [], []]
    function refresh() {
        if (loading)
            return;
        loading = true;
        profiles.refresh();
    }
    function draw() {
        if (!current)
            return;
        serial++;
        let model = Object.assign({
            base: snapshot.total
        }, current, {
            serial: serial,
            scale: histogramScale
        });
        delete model.stats;
        delete model.note;
        payload = (win.reduced ? "0" : "1") + encodeURIComponent(JSON.stringify(model));
    }
    function reset() {
        scroll.contentY = 0;
        reveal.restart();
        render.restart();
    }
    onSectionChanged: {
        tab = 0;
        histogramScale = 0;
        reset();
    }
    onTabChanged: {
        histogramScale = 0;
        reset();
    }
    onHistogramScaleChanged: render.restart()
    onColumnChanged: {
        histogramScale = 0;
        detailsIn.restart();
        render.restart();
    }
    onVisibleChanged: if (visible && !snapshot && !loading)
        refresh()
    Timer {
        id: render
        interval: 1
        onTriggered: page.draw()
    }
    Connections {
        target: win
        function onReducedChanged() {
            render.restart();
        }
    }
    Connections {
        target: profiles
        function onResult(value, reason) {
            page.error = reason;
            if (reason)
                page.payload = "";
            page.snapshot = reason ? null : value;
            page.loading = false;
            page.reset();
        }
    }
    ColumnLayout {
        anchors.fill: parent
        spacing: 10
        RowLayout {
            Layout.fillWidth: true
            Badge {
                label: page.loading ? "Checking reports" : page.error ? "Unavailable" : "Raw profile verified"
                tone: page.error ? theme.warning : page.loading ? theme.secondary : theme.success
            }
            Heading {
                Layout.fillWidth: true
                font.pixelSize: 12
                color: theme.muted
                horizontalAlignment: Text.AlignRight
                text: page.snapshot ? (page.compact ? "" : "Profiled   " + page.snapshot.stamp + "      •      ") + page.snapshot.period : "UCI Online Retail II"
            }
        }
        Grid {
            Layout.fillWidth: true
            columns: page.compact ? 4 : 8
            spacing: 5
            Repeater {
                model: page.labels
                Choice {
                    required property int index
                    required property string modelData
                    objectName: "section" + index
                    width: (parent.width + 5) / parent.columns - 5
                    text: modelData
                    checked: page.section === index
                    onClicked: page.section = index
                }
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
                visible: !!page.error && !page.loading
                title: page.error
                detail: "Verify local artifacts, then refresh."
            }
            Flickable {
                id: scroll
                objectName: "profileScroll"
                anchors.fill: parent
                visible: !!page.snapshot
                clip: true
                contentHeight: body.height + 20
                boundsBehavior: Flickable.StopAtBounds
                ScrollBar.vertical: SlimBar {}
                NumberAnimation {
                    id: reveal
                    target: scroll
                    property: "opacity"
                    from: 0.38
                    to: 1
                    duration: theme.duration
                }
                Column {
                    id: body
                    width: scroll.width - 12
                    spacing: 12
                    Grid {
                        objectName: "profileCards"
                        width: parent.width
                        columns: page.compact ? 2 : 4
                        spacing: 10
                        visible: page.cards.length > 0
                        Repeater {
                            model: page.cards
                            Kpi {
                                required property int index
                                required property var modelData
                                objectName: "profileKpi" + index
                                width: (parent.width + 10) / parent.columns - 10
                                height: page.compact ? 72 : 82
                                caption: page.titles[page.section][index] || ""
                                position: index
                                amount: String(modelData)
                                monetary: false
                                percent: page.section === 4 && index % 2 === 1
                                hint: caption === "Missing customer ID" ? "Anonymous rows still support product analysis." : caption === "Missing description" ? "Blank descriptions limit text analysis." : caption + " · raw CSV"
                            }
                        }
                    }
                    Heading {
                        visible: page.section === 2 || page.section === 4 || page.section === 6
                        width: parent.width
                        wrapMode: Text.Wrap
                        font.pixelSize: 13
                        color: theme.muted
                        text: page.section === 2 && page.cards.length ? "Exact repeat share   " + (100 * page.cards[0] / page.snapshot.total).toFixed(2) + "%   ·   Group and line counts overlap." : page.section === 4 ? "IQR = Q3 − Q1. Flag below Q1 − 1.5 × IQR or above Q3 + 1.5 × IQR. Bulk orders and reversals can be legitimate." : page.section === 6 ? "Transaction lines by source timestamp   /   No timezone conversion." : ""
                    }
                    ProfileTable {
                        visible: page.section === 5 && !!page.snapshot
                        width: parent.width
                        headers: page.compact ? ["Column", "Type", "Present", "Blank", "Blank %"] : ["Column", "Logical type", "Present", "Blank", "Blank %", "Distinct", "Unique %"]
                        contentRows: page.snapshot ? page.snapshot.columns.map(c => [c.name, c.logical, page.fmt(c.valid), page.fmt(c.blank), c.missing, page.fmt(c.distinct), c.unique]) : []
                        selectable: true
                    }
                    Panel {
                        id: detail
                        visible: page.section === 5 && !!page.selected
                        width: parent.width
                        height: detailText.height + 30
                        NumberAnimation {
                            id: detailsIn
                            target: detail
                            property: "opacity"
                            from: 0.3
                            to: 1
                            duration: theme.duration
                        }
                        Heading {
                            id: detailText
                            x: 15
                            y: 15
                            width: parent.width - 30
                            wrapMode: Text.Wrap
                            font.pixelSize: 14
                            text: page.selected ? page.selected.name + "    /    CSV string → " + page.selected.logical + "    /    Counts verified    /    " + page.fmt(page.selected.distinct) + " distinct   ·   " + page.selected.unique + " of present lines\n" + page.selected.warning + (page.column === 4 ? "   " + page.snapshot.period : "") : ""
                        }
                    }
                    ProfileTable {
                        visible: page.section === 7
                        width: parent.width
                        headers: ["Dimension", "Count / base", "Share", "Measure", "Status"]
                        contentRows: page.snapshot?.assessment || []
                    }
                    Panel {
                        width: parent.width
                        visible: !!page.current
                        height: stack.height + 28
                        Column {
                            id: stack
                            x: 14
                            y: 14
                            width: parent.width - 28
                            spacing: 8
                            Flow {
                                width: parent.width
                                spacing: 6
                                Heading {
                                    font.pixelSize: 16
                                    height: 34
                                    verticalAlignment: Text.AlignVCenter
                                    rightPadding: 10
                                    text: ["Raw line share", "Missingness", "Repeat patterns", "Frequency", "IQR screening", "Column detail", "Activity", "Review indicators"][page.section]
                                }
                                Repeater {
                                    model: page.views.length > 1 ? page.views : []
                                    Choice {
                                        required property int index
                                        required property var modelData
                                        text: modelData.title
                                        checked: index === page.tab
                                        onClicked: page.tab = index
                                    }
                                }
                            }
                            Flow {
                                visible: page.current?.kind === "hist"
                                width: parent.width
                                spacing: 6
                                Repeater {
                                    model: ["Signed ln", "Linear", "IQR range"]
                                    Choice {
                                        required property int index
                                        required property string modelData
                                        text: modelData
                                        checked: page.histogramScale === index
                                        onClicked: page.histogramScale = index
                                    }
                                }
                                Choice {
                                    text: "Reset zoom"
                                    onClicked: page.draw()
                                }
                            }
                            Heading {
                                width: parent.width
                                text: page.current?.note || ""
                                wrapMode: Text.Wrap
                                font.pixelSize: 13
                                color: theme.muted
                            }
                            Loader {
                                width: parent.width
                                height: page.current?.kind === "box" ? 215 : page.current?.kind === "heat" ? 250 : 310
                                active: !win.tablesOpen && !!page.payload
                                source: "ProfilePlot.qml"
                                onLoaded: item.source = Qt.binding(() => page.payload)
                            }
                        }
                    }
                    Grid {
                        width: parent.width
                        columns: page.compact ? 2 : 3
                        spacing: 8
                        Repeater {
                            model: page.current?.stats || []
                            Panel {
                                required property var modelData
                                width: (parent.width + 8) / parent.columns - 8
                                height: 44
                                Heading {
                                    x: 12
                                    anchors.verticalCenter: parent.verticalCenter
                                    font.pixelSize: 12
                                    color: theme.muted
                                    text: modelData[0]
                                }
                                Heading {
                                    anchors.right: parent.right
                                    anchors.rightMargin: 12
                                    anchors.verticalCenter: parent.verticalCenter
                                    font.pixelSize: 14
                                    text: typeof modelData[1] === "number" ? (page.current?.sterling ? win.sterling(modelData[1].toFixed(3)) : Number(modelData[1].toFixed(3)).toString()) : modelData[1]
                                }
                            }
                        }
                    }
                    Column {
                        visible: page.section === 7
                        width: parent.width
                        spacing: 8
                        Heading {
                            text: "Report inspection   /   Raw inputs"
                            font.pixelSize: 16
                        }
                        ProfileTable {
                            width: parent.width
                            headers: ["Verified file", "Scope"]
                            contentRows: page.snapshot?.reports || []
                        }
                        Heading {
                            text: "Assessment source   ·   quality_profile.json. Clear means no flags on that check. Accuracy needs independent evidence."
                            width: parent.width
                            wrapMode: Text.Wrap
                            color: theme.muted
                            font.pixelSize: 13
                        }
                    }
                }
            }
        }
    }
    function fmt(n) {
        return Number(n).toLocaleString(Qt.locale("en_US"), "f", 0);
    }
}
