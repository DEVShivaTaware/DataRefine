import QtQuick
import QtQuick.Controls
import QtQuick.Controls.Basic as Basic
import QtQuick.Layouts

Flickable {
    id: page
    objectName: "monitorPage"
    clip: true
    boundsBehavior: Flickable.StopAtBounds
    contentHeight: body.height + 16
    ScrollBar.vertical: SlimBar {}
    property var d: monitor.data
    property int tab: 0
    property int selected: -1
    property int stageFilter: 0
    property int level: 0
    property bool follow: true
    property real elapsed: 0
    property bool compact: width < 850
    property var paused: []
    onFollowChanged: if(!follow) paused=d.logs
    property var visibleLogs: (follow?d.logs:paused).filter(x => (!stageFilter || x.stage===d.stages[stageFilter-1].title) &&
        (!level || x.level===["All","Info","Warning","Error"][level]) &&
        x.line.toLowerCase().includes(search.text.toLowerCase()))
    function tone(s) {
        if (["Completed","Ready","passed","completed","Status checked","Doctor complete","Dry run complete"].includes(s)) return theme.success
        if (["Failed","failed","blocked","Unexpected termination","Startup failed","Invalid event stream","Operation failed"].includes(s)) return theme.error
        if (["Running","Inspecting","Cached","Reuse eligible","Starting"].includes(s)) return theme.secondary
        if (["Pending","Idle","Will validate","Unchecked"].includes(s)) return theme.muted
        return theme.warning
    }
    function request(op) {
        selected=-1
        tab=op==="run" ? 0 : 1
        monitor.request(op)
    }
    Component.onCompleted: if(!d.op && !liveSync.data.busy && !liveSync.data.active) request("status")
    onDChanged: {
        elapsed=d.elapsed
        if(!d.busy && flash) flash.restart()
    }
    Timer {
        running: page.visible && page.d.busy
        interval: 250; repeat: true
        onTriggered: page.elapsed=monitor.elapsed()
    }
    Basic.Dialog {
        id: confirm
        anchors.centerIn: Overlay.overlay
        parent: Overlay.overlay
        width: Math.min(460,win.width-60)
        modal: true
        focus: true
        closePolicy: Popup.CloseOnEscape
        onOpened: standardButton(Dialog.Cancel).forceActiveFocus(Qt.TabFocusReason)
        title: "Run the pipeline?"
        standardButtons: Dialog.Cancel | Dialog.Ok
        contentItem: Label {
            text: "This can acquire data, replace reports, start PostgreSQL, apply migrations and load records. Valid cached stages will be reused. Cancellation waits for a safe boundary."
            wrapMode: Text.WordWrap
        }
        onAccepted: page.request("run")
    }
    Column {
        id: body
        width: page.width-12
        spacing: 12
        SyncPanel { width: parent.width }
        Flow {
            visible: !liveSync.data.active
            enabled: !liveSync.data.busy
            width: parent.width; spacing: 7
            Choice { text: "Run Pipeline"; primary: true; enabled: !d.busy; onClicked: confirm.open() }
            Choice { text: "Dry Run"; enabled: !d.busy; onClicked: page.request("dry") }
            Choice { text: "System Doctor"; enabled: !d.busy; onClicked: page.request("doctor") }
            Choice { text: "Refresh Status"; enabled: !d.busy; onClicked: page.request("status") }
            Choice { text: d.pending ? "Stop requested" : "Request cancellation"; enabled: d.busy && d.op==="run" && !d.pending && ["Running","Starting"].includes(d.state); onClicked: monitor.cancel() }
            Choice { text: "Previous results"; onClicked: page.tab=2 }
        }
        Panel {
            width: parent.width; height: summary.height+28
            NumberAnimation { id: flash; target: parent; property:"opacity"; from:0.65; to:1; duration:theme.duration }
            Column {
                id: summary; x:16;y:14;width:parent.width-32;spacing:7
                RowLayout {
                    width:parent.width
                    Badge { label:d.ready; tone:d.ready==="In progress"?theme.secondary:page.tone(label) }
                    Heading { text:d.pending?"Cancellation requested":d.state; color:page.tone(d.state); Layout.fillWidth:true; font.pixelSize:17 }
                    Heading { text:(d.code!==""?"Exit "+d.code+"    /    ":"")+page.elapsed.toFixed(1)+" s"; font.pixelSize:14 }
                }
                Heading {
                    width:parent.width; font.pixelSize:13
                    text:win.closingAfterRun?"Closing after safe cleanup…":d.details || d.active || (d.op==="run"?"Waiting for the engine":"Read-only inspection   •   No stages executed")
                    wrapMode:Text.Wrap; color:d.details?theme.focus:theme.muted
                }
                RowLayout {
                    width:parent.width
                    Heading { Layout.fillWidth:true; font.pixelSize:12; text:d.op==="run"?"Run   "+(d.run||"Starting…"):"Last success   "+(d.last||"Unavailable"); color:theme.muted }
                    Heading { font.pixelSize:12; text:d.completed+" executed    "+d.cached+" cached    "+d.failed+" failed"; color:theme.muted }
                }
                RowLayout {
                    width:parent.width
                    Rectangle {
                        Layout.fillWidth:true; height:6;radius:3;color:theme.border
                        Rectangle {
                            width:parent.width*(d.completed+d.cached)/d.stages.length;height:6;radius:3;color:theme.secondary
                            Behavior on width { NumberAnimation { duration:theme.duration } }
                        }
                    }
                    Heading { text:(d.completed+d.cached)+" / "+d.stages.length+" stages complete"; font.pixelSize:12 }
                }
            }
        }
        Grid {
            width: parent.width
            columns: page.compact?1:2; spacing:12
            Panel {
                width: page.compact?parent.width:Math.floor(parent.width*0.475)
                height:timeline.height+26
                Column {
                    id:timeline; x:12;y:13;width:parent.width-24;spacing:0
                    Heading { text:d.op==="run"?"Stage timeline":d.op==="doctor"?"Pipeline stages":"Execution plan"; height:32; font.pixelSize:16 }
                    Repeater {
                        model: d.stages.length
                        delegate: Item {
                            id: step
                            required property int index
                            property var row:d.stages[index]
                            property bool opened:page.selected===index
                            width:timeline.width
                            height:34+(opened?info.height+10:0)
                            clip:true
                            Behavior on height { NumberAnimation { duration:theme.duration } }
                            Rectangle { x:9;y:17;width:2;height:parent.height;visible:index<d.stages.length-1;color:theme.border }
                            Rectangle {
                                width:parent.width;height:32;radius:6
                                color:Qt.alpha(page.tone(step.row.state),step.row.state==="Running"?0.2:tap.hovered||step.opened?0.1:0)
                                Behavior on color { ColorAnimation { duration:theme.hover } }
                            }
                            Rectangle {
                                x:4;y:11; width:12;height:12;radius:6;color:theme.card
                                border.color:page.tone(step.row.state);border.width:3
                                Behavior on border.color { ColorAnimation { duration:theme.duration } }
                                Rectangle { anchors.centerIn:parent;width:5;height:5;radius:3;color:theme.secondary;visible:step.row.state==="Running" }
                            }
                            RowLayout {
                                x:25;width:parent.width-31;height:34
                                Heading { text:step.row.title; Layout.fillWidth:true; font.pixelSize:12 }
                                Heading { text:step.row.state; color:page.tone(text);font.pixelSize:12 }
                                Heading { text:step.opened?"−":"+";color:theme.muted;font.pixelSize:15 }
                            }
                            AbstractButton {
                                id:tap; width:parent.width; height:34; hoverEnabled:true
                                Accessible.name:step.row.title+" "+step.row.state
                                background:Rectangle{color:"transparent";border.color:tap.visualFocus?theme.focus:"transparent";radius:6}
                                onClicked:page.selected=step.opened?-1:step.index
                            }
                            Heading {
                                id:info; x:25;y:34;width:parent.width-30;wrapMode:Text.Wrap; font.pixelSize:12;color:theme.muted
                                text:step.row.title+"   ·   "+step.row.state+"\n"+step.row.purpose+"\nDepends on "+step.row.depends+
                                    (["Completed","Cached","Failed"].includes(step.row.state)?"\n"+step.row.seconds.toFixed(3)+" seconds":"")+
                                    (step.row.records?"   ·   "+step.row.records.toLocaleString(Qt.locale("en_US"),"f",0)+" rows":"")+
                                    (["Completed","Cached"].includes(step.row.state)?"\nVerified   ·   "+step.row.output:"")+
                                    (step.row.state==="Failed"||step.row.state==="Blocked"?"\n"+step.row.help:"")
                            }
                        }
                    }
                }
            }
            Panel {
                width:page.compact?parent.width:parent.width-Math.floor(parent.width*0.475)-12
                height:432
                ColumnLayout {
                    anchors.fill:parent;anchors.margins:13;spacing:9
                    Row {
                        spacing:6
                        Repeater {
                            model:["Live log","Readiness","History"]
                            Choice { text:modelData; checked:page.tab===index; onClicked:page.tab=index }
                        }
                    }
                    ColumnLayout {
                        visible:page.tab===0; Layout.fillWidth:true;Layout.fillHeight:true
                        SearchBox { id:search; Layout.fillWidth:true;placeholderText:"Search sanitized messages" }
                        RowLayout {
                            Layout.fillWidth:true
                            Basic.ComboBox { Layout.fillWidth:true; Layout.preferredWidth:145;model:["All stages"].concat(d.stages.map(s=>s.title));currentIndex:page.stageFilter; onActivated:i=>page.stageFilter=i }
                            Basic.ComboBox { Layout.preferredWidth:113;model:["All","Info","Warning","Error"];onActivated:i=>page.level=i }
                        }
                        RowLayout {
                            Choice { text:page.follow?"Auto-scroll on":"Scroll paused";checked:page.follow;onClicked:{page.follow=!page.follow;if(page.follow)log.positionViewAtEnd()} }
                            Choice { text:"Copy"; enabled:page.visibleLogs.length>0; onClicked:{copyBox.text=page.visibleLogs.map(x=>x.line).join("\n");copyBox.selectAll();copyBox.copy()} }
                            TextEdit { id:copyBox;visible:false;textFormat:TextEdit.PlainText }
                            Heading { Layout.fillWidth:true; text:d.truncated?"Truncated · UTC":"UTC";font.pixelSize:12;color:theme.muted }
                        }
                        ListView {
                            id:log;Layout.fillHeight:true;Layout.fillWidth:true;clip:true;spacing:7
                            model:page.visibleLogs
                            onCountChanged:if(page.follow)Qt.callLater(()=>log.positionViewAtEnd())
                            ScrollBar.vertical:SlimBar {}
                            delegate:Heading {
                                width:log.width-12;text:modelData.line;wrapMode:Text.Wrap;font.pixelSize:12
                                color:modelData.level==="Info"?theme.muted:modelData.level==="Warning"?theme.warning:theme.error
                                Component.onCompleted:appear.start()
                                NumberAnimation { id:appear; target:parent;property:"opacity";from:0.4;to:1;duration:theme.hover }
                            }
                        }
                    }
                    Item {
                        visible:page.tab===1;Layout.fillWidth:true;Layout.fillHeight:true
                        Skeleton { anchors.fill:parent;visible:d.busy&&d.op!=="run"&&!d.checks.length }
                        Column {
                            anchors.fill:parent
                            Heading { text:d.inspected ? "Last inspection   /   "+d.inspected : "No completed inspection";width:parent.width;height:27;color:theme.muted;font.pixelSize:12 }
                            Heading { visible:!d.checks.length && d.op==="run";text:"Run System Doctor after the current operation.";font.pixelSize:12 }
                            Repeater {
                                model:d.checks
                                RowLayout {
                                    width:parent.width;height:24
                                    Heading { Layout.fillWidth:true;text:modelData.name;font.pixelSize:13 }
                                    Heading { text:modelData.state; color:page.tone(text);font.pixelSize:13 }
                                }
                            }
                        }
                    }
                    ListView {
                        id:history;visible:page.tab===2;Layout.fillWidth:true;Layout.fillHeight:true;clip:true;spacing:10
                        model:d.history
                        ScrollBar.vertical:SlimBar {}
                        Heading { visible:!history.count;text:"No previous results available";font.pixelSize:14 }
                        delegate:Rectangle {
                            width:history.width-11; height:record.height+20;radius:9;color:theme.sidebar
                            Column {
                                id:record;x:10;y:10;width:parent.width-20;spacing:5
                                Heading { text:modelData.result.toUpperCase()+"   /   "+modelData.duration.toFixed(3)+" s";color:page.tone(modelData.result);font.pixelSize:14 }
                                Heading { text:modelData.id;font.pixelSize:13 }
                                Heading { text:modelData.start.slice(0,19)+"   →   "+modelData.end.slice(0,19)+" UTC";font.pixelSize:12;width:parent.width;wrapMode:Text.Wrap;color:theme.muted }
                                Heading { text:"Source   "+(modelData.source.slice(0,16)||"Unavailable")+"   /   "+(modelData.verified?"Verified at completion":"Unverified");font.pixelSize:12;color:theme.muted }
                                Heading { width:parent.width;wrapMode:Text.Wrap;font.pixelSize:12;text:modelData.states.map((v,i)=>d.stages[i].title+" · "+(v==="reused"?"cached":v)).join("    /    ") }
                            }
                        }
                    }
                }
            }
        }
    }
}
