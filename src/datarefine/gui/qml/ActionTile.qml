import QtQuick
import QtQuick.Controls
AbstractButton {
    id: btn
    Accessible.name: text
    Keys.onReturnPressed: click()
    Keys.onEnterPressed: click()
    property string glyph
    property bool selected: false
    property bool iconOnly: true
    implicitHeight: 36
    implicitWidth: 38
    hoverEnabled: true
    focusPolicy: Qt.StrongFocus
    ToolTip.visible: iconOnly && (hovered || visualFocus)
    ToolTip.text: text
    ToolTip.delay: 350
    background: Rectangle {
        radius: 8
        color: btn.selected ? theme.selected : btn.hovered ? theme.surface : "transparent"
        border.width:btn.activeFocus ? theme.outline : 1
        border.color: btn.activeFocus ? theme.focus : "transparent"
        Behavior on color { ColorAnimation { duration: theme.hover } }
        Rectangle { visible: btn.selected; width: 3; height: 21; radius: 2; color: theme.focus; anchors.verticalCenter: parent.verticalCenter }
    }
    contentItem: Row {
        Heading { width: btn.iconOnly ? btn.width : 40; height: btn.height; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter; font.family: "Segoe MDL2 Assets"; font.pixelSize: 16; text: btn.glyph; color: btn.selected ? theme.focus : theme.muted }
        Heading { visible: !btn.iconOnly; text: btn.text; height: btn.height; verticalAlignment: Text.AlignVCenter; color: btn.selected ? theme.ink : theme.muted; font.pixelSize: 13; font.weight: btn.selected ? Font.DemiBold : Font.Normal }
    }
}
