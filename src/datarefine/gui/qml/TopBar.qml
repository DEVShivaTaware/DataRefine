import QtQuick
import QtQuick.Controls
import QtQuick.Controls.Basic as Basic
import QtQuick.Layouts
RowLayout {
    spacing: 10
    function askImport(){desktopPrefs.data.confirm ? approval.open() : win.openImport()}
    function reload(){if(refresh.enabled)refresh.click()}
    Basic.Dialog {
        id: approval; parent:Overlay.overlay
        title:"Open the dataset library?"
        modal: true
        focus: true
        closePolicy: Popup.CloseOnEscape
        onOpened: standardButton(Dialog.Cancel).forceActiveFocus(Qt.TabFocusReason)
        anchors.centerIn:Overlay.overlay
        standardButtons: Dialog.Ok | Dialog.Cancel
        onAccepted:win.openImport()
    }
    ActionTile { objectName: "collapse"; glyph: "\uE700"; text: "Toggle navigation"; onClicked: win.collapsed=!win.collapsed }
    Heading { text: win.pages[win.page]; font.pixelSize: 25; Layout.fillWidth: true }
    Choice {
        objectName: "importDataset"
        text: win.width<960?"Import":"Import dataset"
        primary: true
        enabled: !liveSync.data.busy && !monitor.data.busy
        onClicked:askImport()
    }
    Choice {
        property var sync: liveSync.data
        text: (sync.enabled?"Auto":"Sync")+"  ·  "+(sync.pending?"Pending":sync.enabled && sync.state==="Disabled"?"Watching":sync.state)
        Layout.maximumWidth: win.width<920?140:244
        Accessible.name: text+"  Last verified "+sync.last
        onClicked: win.page=4
    }
    Badge {
        visible: !liveSync.data.active && win.width>1160 && win.page<9 && win.page!==4 && !win.business && win.width>800 && win.page!==1 && win.page!==2 && win.page!==3
        label: win.busy ? win.payload ? "Refreshing" : "Loading" : win.payload ? "Reports verified" : win.phase
        tone: win.busy ? theme.secondary : win.payload ? theme.success : theme.warning
    }
    ActionTile { objectName: "reduce"; glyph: "\uE945"; selected: theme.reduced; text: "Reduce motion"; onClicked: desktopPrefs.setValue("motion",theme.reduced?"Standard":"Reduced") }
    ActionTile { id:refresh; objectName: "refresh"; glyph: "\uE72C"; text: win.page>=11?"Refresh diagnostics":win.page===9?"Inspect database":win.page===4?"Refresh status":win.page===1?"Reload rows":"Refresh reports"; enabled: win.page>=11?!health.data.busy:win.page===4 && liveSync.data.active?false:monitor.data.busy?false:win.page===4?true:win.business?!analyticsPage.loading:win.page===3?!cleaningPage.loading:win.page===2?!profiling.loading:win.page===1?!dataset.loading:!win.busy; onClicked: win.page>=11?health.refresh(false):win.page===9?databaseDesk.item.refresh():win.page===10?reportDesk.item.refresh():win.page===4?monitor.request("status"):win.business?analyticsPage.refresh():win.page===3?cleaningPage.refresh():win.page===2?profiling.refresh():win.page===1?dataset.reload(0):win.refreshRequested() }
}
