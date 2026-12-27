import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
Panel {
    id: card
    required property int position
    required property string amount
    required property string caption
    required property string hint
    property real value: 0
    property real targetValue: Number(amount)
    property bool started: false
    property bool percent: position>=6
    property bool exact: false
    property bool monetary: position===1 || position===2
    activeFocusOnTab: true
    readonly property bool pounds: monetary || exact
    readonly property string formatted: pounds && amount ? win.sterling(amount) : amount
    Accessible.name: caption+" "+formatted+" "+hint
    border.color: activeFocus ? theme.focus : mouse.hovered ? theme.primary : theme.border
    Behavior on border.color { ColorAnimation { duration: theme.hover } }
    HoverHandler { id: mouse }
    ToolTip.visible: mouse.hovered || activeFocus
    ToolTip.text: hint + (pounds ? "  ·  "+formatted+" GBP" : "")
    ToolTip.delay: 350
    opacity: 0
    Component.onCompleted: enter.start()
    onTargetValueChanged: if(started) value=targetValue
    SequentialAnimation {
        id: enter
        PauseAnimation { duration: theme.reduced ? 0 : card.position*42 }
        ScriptAction { script: { card.started=true; card.value=card.targetValue; card.opacity=1 } }
    }
    Behavior on opacity { NumberAnimation { duration: theme.duration } }
    Behavior on value { NumberAnimation { duration: theme.counter; easing.type: theme.curve } }
    Column {
        x: 16; width: parent.width-32; anchors.verticalCenter: parent.verticalCenter; spacing: 6
        Heading { width: parent.width; text: card.caption+(card.pounds?"  ·  GBP":""); font.pixelSize: 13; color: theme.muted }
        Heading {
            width: parent.width; font.pixelSize: 26; minimumPixelSize: 15; fontSizeMode: Text.HorizontalFit
            color: card.position===2 ? theme.secondary : theme.ink
            text: !card.amount ? "N/A" : card.pounds ? (card.value===card.targetValue ? card.formatted : win.sterling(card.value.toFixed(3))) : card.value.toLocaleString(Qt.locale("en_US"),"f",card.percent ? 2 : 0)+(card.percent?"%":"")
        }
    }
}
