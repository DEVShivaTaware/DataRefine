import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Item {
    id: page
    objectName: "cleanPage"
    property var snapshot: null
    property int section: 0
    property int tab: 0
    property int column: 0
    property bool compact: width < 790
    property bool loading: false
    property string error: ""
    property int serial: 0
    property string payload: ""
    readonly property var item: snapshot?.sections[section]
    readonly property var activeChart: item?.plots[tab]
    readonly property bool timeline: section === 2 || section === 10
    function refresh() {
        if (loading)
            return;
        loading = true;
        cleaning.refresh();
    }
    function draw() {
        if (!activeChart)
            return;
        serial++;
        payload = (win.reduced ? "0" : "1") + encodeURIComponent(JSON.stringify(Object.assign({}, activeChart, {
            serial: serial
        })));
    }
    function reset() {
        scroll.contentY = 0;
        transitionIn.restart();
        chartUpdate.restart();
    }
    onVisibleChanged: if (visible && !snapshot && !loading)
        refresh()
    onSectionChanged: {
        tab = 0;
        column = 0;
        reset();
    }
    onTabChanged: chartUpdate.restart()
    Timer {
        id: chartUpdate
        interval: 1
        onTriggered: page.draw()
    }
    Connections {
        target: win
        function onReducedChanged() {
            chartUpdate.restart();
        }
    }
    Connections {
        target: cleaning
        function onResult(data, reason) {
            page.error = reason;
            if (reason)
                page.payload = "";
            page.snapshot = reason ? null : data;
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
                label: page.loading ? "Checking reports" : page.error ? "Unavailable" : "Audit verified"
                tone: page.loading ? theme.secondary : page.error ? theme.warning : theme.success
            }
            Heading {
                Layout.fillWidth: true
                font.pixelSize: 13
                color: theme.muted
                horizontalAlignment: Text.AlignRight
                text: page.snapshot ? "Run " + page.snapshot.run + "…   /   Policy  " + page.snapshot.policy + "   /   " + (page.compact ? "Snapshot" : "Matches last successful pipeline") : "Local reports"
            }
        }
        Grid {
            Layout.fillWidth: true
            columns: page.compact ? 4 : 6
            spacing: 5
            Repeater {
                model: page.snapshot?.sections || []
                Choice {
                    required property int index
                    required property var modelData
                    width: (parent.width + 5) / parent.columns - 5
                    implicitHeight: 31
                    checked: page.section === index
                    text: modelData.name
                    onClicked: page.section = index
                }
            }
            Badge {
                visible: !!page.snapshot && !page.compact
                label: "Read only"
                tone: theme.secondary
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
                visible: !page.loading && !!page.error
                title: page.error
                detail: "Check audit files and run identities, then refresh."
            }
            Flickable {
                id: scroll
                objectName: "cleanScroll"
                anchors.fill: parent
                clip: true
                visible: !!page.snapshot
                boundsBehavior: Flickable.StopAtBounds
                contentHeight: body.height + 20
                ScrollBar.vertical: SlimBar {}
                NumberAnimation {
                    id: transitionIn
                    target: scroll
                    property: "opacity"
                    from: 0.32
                    to: 1
                    duration: theme.duration
                }
                Column {
                    id: body
                    width: scroll.width - 12
                    spacing: 10
                    Row {
                        spacing: 12
                        Heading {
                            text: page.item?.title || ""
                            font.pixelSize: 18
                        }
                        Badge {
                            visible: page.section === 9
                            label: "Decimal match"
                            tone: theme.success
                        }
                    }
                    Heading {
                        text: page.item?.note || ""
                        width: parent.width
                        wrapMode: Text.Wrap
                        font.pixelSize: 13
                        color: theme.muted
                    }
                    Grid {
                        objectName: "cleanCards"
                        width: parent.width
                        columns: page.compact ? 2 : 4
                        spacing: 10
                        visible: !!page.item?.cards.length
                        Repeater {
                            model: page.item?.cards || []
                            Kpi {
                                required property int index
                                required property var modelData
                                width: (parent.width + 10) / parent.columns - 10
                                height: 76
                                position: index
                                caption: modelData[0].replace(" %", "").replace(" · exact", "")
                                amount: modelData[1]
                                percent: modelData[0].endsWith("%")
                                monetary: false
                                exact: modelData[0].endsWith("exact")
                                hint: exact ? caption : caption + " · " + amount + (percent ? "%" : "")
                            }
                        }
                    }
                    Loader {
                        width: parent.width
                        visible: active
                        active: page.timeline && !!page.snapshot
                        sourceComponent: Component {
                            AuditSteps {}
                        }
                    }
                    Panel {
                        visible: !!page.activeChart
                        width: parent.width
                        height: chartStack.height + 26
                        Column {
                            id: chartStack
                            x: 14
                            y: 12
                            width: parent.width - 28
                            spacing: 5
                            Flow {
                                width: parent.width
                                spacing: 8
                                Repeater {
                                    model: page.item?.plots || []
                                    Choice {
                                        required property int index
                                        required property var modelData
                                        text: modelData.title
                                        checked: page.tab === index
                                        onClicked: page.tab = index
                                    }
                                }
                            }
                            Loader {
                                width: parent.width
                                height: page.activeChart?.kind === "ring" ? 270 : page.section === 0 ? 205 : 225
                                active: !!page.payload
                                source: "ProfilePlot.qml"
                                onLoaded: {
                                    item.objectName = "cleanPlot";
                                    item.source = Qt.binding(() => page.payload);
                                }
                            }
                        }
                    }
                    Loader {
                        width: parent.width
                        visible: active
                        active: page.section === 8 && !!page.snapshot
                        sourceComponent: Component {
                            Lineage {}
                        }
                    }
                    ProfileTable {
                        visible: !!page.item?.headers.length
                        width: parent.width
                        headers: page.item?.headers || []
                        contentRows: (page.item?.rows || []).map(row => {
                            if (page.section === 9)
                                return [row[0], win.sterling(row[1])]
                            if (page.section === 4 && row[2] !== "Not available")
                                return [row[0], row[1], win.sterling(row[2]), win.sterling(row[3])]
                            if (page.section === 1 && row[0] === "Signed amount (GBP)")
                                return [row[0], win.sterling(row[1]), win.sterling(row[2]), win.sterling(row[3]), row[4]]
                            return row
                        })
                        selectable: page.section === 6
                    }
                    Panel {
                        width: parent.width
                        visible: page.section === 6
                        height: explanation.height + 26
                        Heading {
                            id: explanation
                            x: 14
                            y: 13
                            width: parent.width - 28
                            font.pixelSize: 14
                            wrapMode: Text.Wrap
                            text: page.section === 6 && page.snapshot ? page.item.rows[page.column][0] + "   /   " + page.snapshot.rules[page.column] : ""
                        }
                    }
                    Heading {
                        visible: page.section === 1
                        text: "Exact repeats and outliers remain flagged. Signed amounts use GBP (£). Scroll over truncated cells for details."
                        font.pixelSize: 13
                        color: theme.muted
                        width: parent.width
                        wrapMode: Text.Wrap
                    }
                }
            }
        }
    }
}
