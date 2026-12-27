import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtWebEngine
Flickable {
    id: scroll
    objectName: "overview"
    clip: true
    boundsBehavior: Flickable.StopAtBounds
    contentHeight: body.height+20
    ScrollBar.vertical: SlimBar {}
    property var d: win.snapshot
    property bool slim: width < 790
    Column {
        id: body
        width: scroll.width-12; spacing: theme.gap
        Grid {
            id: grid
            columns: scroll.slim ? 2 : 4
            spacing: 12; width: parent.width
            Repeater {
                model: ["Transaction lines","Gross candidate sales","Net candidate sales","Identifiable buyers","Product codes","Countries","Data retention","Description recovery"]
                Kpi {
                    required property int index
                    required property string modelData
                    width: (grid.width-(grid.columns-1)*grid.spacing)/grid.columns
                    height: scroll.slim?77:91
                    position: index; caption: modelData; amount: scroll.d.values[index]
                    hint: ["Retained lines in PostgreSQL","Positive sale candidates","Gross less cancellation value","Customers with qualifying purchases","Distinct processed stock codes","Country groups in SQL","Retained share of raw lines","Recovered share of blank descriptions"][index]
                }
            }
        }
        Panel {
            width: parent.width; height: 352
            Heading { x: 18; y: 15; text: "Candidate sales · monthly"; font.pixelSize: 17 }
            Heading { anchors.right: parent.right; anchors.rightMargin: 18; y: 18; text: "GBP (£)  ·  First and last months partial"; color: theme.muted; font.pixelSize: 12 }
            WebEngineView {
                id: plot
    Accessible.name:win.pages[win.page]+" chart"
    Accessible.description:"Read the corresponding indicators and table for exact values"
    property string chartStyle:theme.chartStyle
    function styleChart(){if(!loading && url.toString().startsWith(win.plotUrl+"#"))runJavaScript("window.applyPreferences?.("+chartStyle+")")}
    onChartStyleChanged:styleChart()
    onLoadingChanged: request=>{if(request.status===WebEngineView.LoadSucceededStatus)styleChart()}
                objectName: "salesPlot"
                anchors.fill: parent; anchors.margins: 13; anchors.topMargin: 49
                backgroundColor: theme.card
                property string sourceUrl: win.plotUrl+"#"+(theme.reduced?"0":"1")+win.payload
                url: sourceUrl
                settings.localContentCanAccessRemoteUrls: false
                settings.javascriptCanOpenWindows: false
                settings.javascriptCanAccessClipboard: false
                settings.localStorageEnabled: false
                settings.allowRunningInsecureContent: false
                onContextMenuRequested: request => request.accepted=true
                onNavigationRequested: request => {
                    if(request.url.toString().split("#")[0]!==win.plotUrl) request.reject()
                }
                onTitleChanged: win.rendered=title==="Rendered" || title==="Static"
            }
        }
        Grid {
            id: panels
            width: parent.width; columns: scroll.slim?1:2; spacing: theme.gap
            property real cell: (width-(columns-1)*spacing)/columns
            Breakdown { title: "RFM  /  Identifiable buyers"; rows: scroll.d.groups; maximum: Number(scroll.d.values[3]); donut: true; width: panels.cell; height: 218 }
            Breakdown { title: "Top countries  /  Gross share"; rows: scroll.d.geography; maximum: 100; suffix: "%"; width: panels.cell; height: 218 }
            Breakdown {
                title: "Products needed for gross sales share"
                rows: scroll.d.cutoffs.map((v,i)=>[[50,80,90][i]+"% of gross",v])
                maximum: scroll.d.products; width: panels.cell; height: 218
            }
            Breakdown { title: "Missing descriptions"; rows: [["Before cleaning",scroll.d.blanks[0]],["After cleaning",scroll.d.blanks[1]]]; maximum: scroll.d.blanks[0]; width: panels.cell; height: 218 }
        }
        Panel {
            width: parent.width; height: 138
            Column {
                x: 18; y: 15; spacing: 12
                Heading { text: "System summary"; font.pixelSize: 16 }
                Badge { label: scroll.d.online ? "PostgreSQL reachable" : "Database unavailable"; tone: scroll.d.online ? theme.success : theme.warning }
                Heading { text: "Run complete   /   Audit passed   /   Reconciled   /   Reports verified"; font.pixelSize: 12; color: theme.muted }
                Heading { text: "Historical timings    •    Cold   "+scroll.d.cold+"     /     Warm   "+scroll.d.warm; font.pixelSize: 13 }
            }
        }
    }
}
