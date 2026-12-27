import QtQuick
import QtWebEngine

WebEngineView {
    id: plot
    Accessible.name:win.pages[win.page]+" chart"
    Accessible.description:"Read the corresponding indicators and table for exact values"
    property string chartStyle:theme.chartStyle
    function styleChart(){if(!loading && url.toString().startsWith(win.plotUrl+"#"))runJavaScript("window.applyPreferences?.("+chartStyle+")")}
    onChartStyleChanged:styleChart()
    onLoadingChanged: request=>{if(request.status===WebEngineView.LoadSucceededStatus)styleChart()}
    objectName: "profilePlot"
    property string source: ""
    url: source ? win.plotUrl + "#" + source : ""
    backgroundColor: theme.card
    settings.localContentCanAccessRemoteUrls: false
    settings.javascriptCanOpenWindows: false
    settings.javascriptCanAccessClipboard: false
    settings.localStorageEnabled: false
    settings.allowRunningInsecureContent: false
    onContextMenuRequested: request => request.accepted = true
    onNavigationRequested: request => {
        if (request.url.toString().split("#")[0] !== win.plotUrl)
            request.reject();
    }
    Heading {
        anchors.centerIn: parent
        visible: plot.title === "Failed"
        text: "Chart unavailable"
    }
}
