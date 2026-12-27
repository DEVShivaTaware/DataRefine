import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
Rectangle {
    objectName: "sidebar"
    color: theme.sidebar
    clip: true
    width: win.collapsed ? 68 : 228
    Behavior on width { NumberAnimation { duration: theme.duration; easing.type: theme.curve } }
    Row {
        x: 18; y: 20; spacing: 10
        Rectangle {
            width: 32; height: 32; radius: 9; color: theme.primary
            Row {
                anchors.centerIn: parent; spacing: 3; height: 18
                Repeater { model: [9,18,13]; Rectangle { width: 4; height: modelData; y: 18-height; radius: 2; color: "white" } }
            }
        }
        Heading { visible: !win.collapsed; text: "DataRefine"; font.pixelSize: 21 }
    }
    Flickable {
        id: navScroll; y: 72; height: parent.height-y; width: parent.width; contentHeight: links.height+18; clip: true
        ScrollBar.vertical: SlimBar {}
        Column {
            id: links
            x: 12; spacing: 3
            Repeater {
                model: win.pages
                Column {
                    required property int index
                    required property string modelData
                    Heading {
                        visible: [0,5,9].includes(index)
                        height: 31; x: 11
                        font.pixelSize: 10; font.letterSpacing: 1.4; color: theme.muted
                        verticalAlignment: Text.AlignVCenter
                        text: win.collapsed ? "—" : index===0 ? "WORKSPACE" : index===5 ? "ANALYTICS" : "SYSTEM"
                    }
                    ActionTile {
                        onActiveFocusChanged:if(activeFocus){
                            let pos=mapToItem(links,0,0).y
                            navScroll.contentY=Math.max(0,Math.min(pos,Math.max(navScroll.contentY,pos+height-navScroll.height)))
                        }
                        objectName: "nav"+index
                        width: win.collapsed ? 44 : 204
                        iconOnly: win.collapsed
                        selected: win.page===index
                        text: modelData
                        glyph: ["\uE80F","\uE8B7","\uE9D9","\uE74D","\uE9D2","\uE9D5","\uE7B8","\uE716","\uE774","\uE7F1","\uE8A5","\uE95E","\uE713"][index]
                        onClicked: win.page=index
                    }
                }
            }
        }
    }
}
