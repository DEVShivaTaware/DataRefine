import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ApplicationWindow {
    id: win
    required property string plotUrl
    property var snapshot: ({})
    readonly property string payload: snapshot.payload || ""
    property bool rendered: false
    property bool busy: true
    property string phase: "Loading"
    function sterling(value) {
        // Keep exact decimal strings out of floating-point arithmetic.
        let parts = String(value).split(".")
        let negative = parts[0].startsWith("-")
        let units = parts[0].replace("-", "").replace(/\B(?=(\d{3})+(?!\d))/g, ",")
        return (negative ? "-£" : "£") + units + "." + (parts[1] || "").padEnd(3, "0")
    }
    property bool resuming: false
    property bool tablesOpen: false
    property int page: 0
    readonly property bool business: page>=5 && page<=8
    property bool collapsed: desktopPrefs.data.collapsed || width < theme.compact
    property alias reduced: theme.reduced
    signal refreshRequested()
    signal generationRefresh()
    onGenerationRefresh: {
        staleDashboards=false
        dataset.batch=({rows:[]})
        dataset.started=true
        dataset.reload(0)
    }
    signal verifiedRefresh()
    signal refreshFailed()
    property bool closingAfterRun: false
    property bool staleDashboards: false
    readonly property bool processing: monitor.data.busy && monitor.data.op==="run"
    onVerifiedRefresh: {
        staleDashboards=false
        if(databaseDesk.item) databaseDesk.item.refresh()
        if(reportDesk.item) reportDesk.item.refresh()
        dataset.started=true
        dataset.reload(0)
    }
    onRefreshFailed: {
        staleDashboards=true
        profiling.loading=false
        cleaningPage.loading=false
        analyticsPage.loading=false
    }
    onClosing: close => {
        if(liveSync.data.busy) {
            close.accepted=false
            closingAfterRun=true
            win.page=4
            liveSync.watch(false)
            liveSync.cancel()
        } else if(monitor.data.busy) {
            close.accepted=false
            closingAfterRun=true
            win.page=4
            monitor.cancel()
        } else desktopPrefs.rememberWindow()
    }
    Connections {
        target: monitor
        function onChanged() {
            if(win.closingAfterRun && !monitor.data.busy) Qt.callLater(win.close)
        }
    }
    Connections {
        target: liveSync
        function onChanged() {
            if(win.closingAfterRun && !liveSync.data.busy) Qt.callLater(win.close)
        }
    }
    readonly property var pages: ["Overview", "Dataset Explorer", "Data Profiling", "Data Cleaning",
        "Pipeline Monitor", "Sales Analytics", "Product Analytics", "Customer Analytics",
        "Geographical Analytics", "Database Explorer", "Reports", "System Health", "Settings"]
    visible: true
    width: 1250; height: 830; minimumWidth: 720; minimumHeight: 540
    onWidthChanged: if(width<theme.compact) collapsed=true
    Component.onCompleted:collapsed=desktopPrefs.data.collapsed || width<theme.compact
    title: "DataRefine"
    color: theme.background
    font.family: "Segoe UI"
    Theme { id: theme }
    palette.window: theme.card
    palette.windowText: theme.ink
    palette.button: theme.sidebar
    palette.buttonText: theme.ink
    palette.base: theme.card
    palette.text: theme.ink
    palette.highlight: theme.primary
    palette.highlightedText: "white"
    palette.toolTipBase: theme.sidebar
    palette.toolTipText: theme.ink
    property int section: 0
    function openImport() {
        if (monitor.data.busy || liveSync.data.busy || tables.data.busy || (tablesOpen && !["active","retail","library"].includes(tables.data.step))) return
        win.page=0
        win.tablesOpen=true
        tables.request("library",{})
    }
    Shortcut { sequence:"Ctrl+,"; onActivated: win.page=12 }
    Shortcut { sequence:"F1"; onActivated: {win.section=12; win.page=12} }
    Shortcut { sequence:"Ctrl+O"; onActivated:bar.askImport() }
    Shortcut { sequence:"Ctrl+R"; enabled:bar.visible; onActivated:bar.reload() }
    Item {
    id: canvasArea
    scale: Math.min(desktopPrefs.data.scale/100,win.width/720,win.height/540)
    transformOrigin: Item.TopLeft
    width: win.width/scale
    height: win.height/scale
    Sidebar { id: rail; height: parent.height }
    ColumnLayout {
        anchors { left: rail.right; right: parent.right; top: parent.top; bottom: parent.bottom; margins: 22 }
        spacing: 10
        Loader {
            Layout.fillWidth: true
            Layout.fillHeight: true
            visible: win.tablesOpen && win.page<11
            objectName: "tableLoader"
            active: win.tablesOpen
            source: "TablesPage.qml"
        }
        TopBar { id:bar; Layout.fillWidth: true; visible: !win.tablesOpen || win.page>=11 }
        Loader {
            id: toolsPage
            Layout.fillWidth:true
            Layout.fillHeight:true
            visible: win.page>=11
            active:visible
            source:win.page===11?"HealthPage.qml":"SettingsPage.qml"
        }
        Heading {
            Layout.fillWidth: true
            visible: !win.tablesOpen && win.page<11
            color: theme.muted; font.pixelSize: 13
            text: liveSync.data.active ? "Retail CSV    /    Generation "+liveSync.data.active.slice(0,12)+"    /    Verified "+liveSync.data.last.slice(0,19)+" UTC" : win.page===4 ? "DataRefine   /   Operations    •    Local processing" : win.processing ? "Processing   •   Showing previously verified results" : win.staleDashboards ? "Earlier results   •   Dashboard refresh failed" : "DataRefine   /   UCI Online Retail II" + (win.business ? "      •      Candidate metrics   /   GBP" : win.page===3 ? "      •      Historical audit" : win.page===2 ? "      •      Raw CSV" : win.payload ? "      •      Last success   " + win.snapshot.completed : "")
        }
        ProgressBar { Accessible.name:"Loading dashboard"; visible: !win.tablesOpen && win.page<11; Layout.fillWidth: true; Layout.preferredHeight: 3; opacity: win.busy?1:0; indeterminate: win.busy && !theme.reduced }
        PageFrame {
            visible: !win.tablesOpen && win.page<11
            Layout.fillWidth: true; Layout.fillHeight: true
            Loader {
                anchors.fill: parent
                sourceComponent: win.payload ? overview : win.busy ? loading : problem
                visible: !win.page
            }
            Component { id: overview; Overview {} }
            Component { id: loading; Skeleton {} }
            Component { id: problem; Notice { title: win.phase; detail: "Check pipeline status, then refresh the reports." } }
            ExplorerPage { id: dataset; anchors.fill: parent; visible: win.page===1 }
            ProfilePage { id: profiling; anchors.fill: parent; visible: win.page===2 }
            CleanPage { id: cleaningPage; anchors.fill: parent; visible: win.page===3 }
            BusinessPage { id: analyticsPage; anchors.fill: parent; visible: win.business }
            Loader {
                anchors.fill: parent
                property bool opened: false
                visible: win.page===4
                onVisibleChanged: if (visible) opened=true
                active: opened
                source: "MonitorPage.qml"
            }
            Loader {
                id: databaseDesk
                anchors.fill: parent
                visible: win.page===9
                active: false
                onVisibleChanged: if(visible) active=true
                sourceComponent: Component { DeskPage { books:false; objectName:"dbPanel" } }
            }
            Loader {
                id: reportDesk
                anchors.fill: parent
                visible: win.page===10
                active: false
                onVisibleChanged: if(visible) active=true
                sourceComponent: Component { DeskPage { books:true; objectName:"reportsPanel" } }
            }
        }
        }
    }
}
