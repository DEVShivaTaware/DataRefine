import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
Panel {
    id: box
    required property string title
    required property var rows
    required property real maximum
    property string suffix: ""
    property bool donut: false
    property real progress: 0
    property var colors: ["#9196FF","#22D3EE","#34D399","#FBBF24","#F486A1","#739BEF","#BDD3EE"]
    Component.onCompleted: progress=1
    Behavior on progress { NumberAnimation { duration: theme.counter; easing.type: theme.curve } }
    Heading { x: 18; y: 15; text: box.title; font.pixelSize: 16 }
    Canvas {
        id: ring
        visible: box.donut && box.width>390
        width: visible ? 120 : 0; height: width; x: 16; y: 72
        property real fraction: box.progress
        onFractionChanged: requestPaint()
        onVisibleChanged: requestPaint()
        Connections { target: box; function onRowsChanged(){ring.requestPaint()} }
        onPaint: {
            if(!visible) return
            let c=getContext("2d")
            c.clearRect(0,0,width,height)
            let start=-Math.PI/2
            c.lineWidth=17
            box.rows.forEach((r,i)=>{
                let stop=start+2*Math.PI*r[1]/box.maximum*fraction
                c.beginPath(); c.strokeStyle=box.colors[i]; c.arc(60,60,49,start,stop); c.stroke()
                start=stop
            })
        }
    }
    Column {
        x: ring.width+18; y: 48; width: parent.width-x-18
        Repeater {
            model: box.rows
            Item {
                required property int index
                required property var modelData
                width: parent.width; height: 161/box.rows.length
                Rectangle { visible: box.donut; width: 8; height: 8; radius: 4; color: box.colors[index]; y: 8 }
                Heading { x: box.donut?16:0; text: modelData[0]; font.pixelSize: 13; color: theme.muted; width: parent.width-85 }
                Heading { anchors.right: parent.right; text: Number(modelData[1]).toLocaleString(Qt.locale("en_US"),"f",box.suffix?2:0)+box.suffix; font.pixelSize: 13 }
                Rectangle {
                    visible: !box.donut; width: parent.width; height: 6; y: 21; color: theme.border; radius: 3
                    Rectangle {
                        radius: 3; color: box.colors[index%2]; height: parent.height
                        width: parent.width*modelData[1]/Math.max(1,box.maximum)*box.progress
                    }
                }
            }
        }
    }
}
