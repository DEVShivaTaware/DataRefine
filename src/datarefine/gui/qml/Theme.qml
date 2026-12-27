import QtQuick

QtObject {
    readonly property var prefs: desktopPrefs.data
    readonly property bool light: prefs.theme==="Light" || (prefs.theme==="System" && Qt.styleHints.colorScheme===Qt.Light)
    readonly property int outline: prefs.focus?3:1
    readonly property color surface:light?"#E9EFF9":"#24324A"
    readonly property color selected:light?"#DCE4FF":"#323562"
    readonly property string chartStyle:JSON.stringify({light:light,contrast:prefs.contrast,accessible:prefs.palette==="Accessible",legends:prefs.legends,tips:prefs.tips,animation:prefs.animation&&!reduced,compact:prefs.compact})
    readonly property color background: light ? "#EFF3FA" : "#0B0F19"
    readonly property color sidebar: light ? "#FAFBFF" : "#111827"
    readonly property color card: light ? "#FFFFFF" : "#151D2E"
    readonly property color primary: light ? "#4846C6" : "#6366F1"
    readonly property color secondary: light ? "#006079" : "#22D3EE"
    readonly property color success: light ? "#056545" : "#10B981"
    readonly property color warning: light ? "#894500" : "#F59E0B"
    readonly property color error: light ? "#B32239" : "#EF4444"
    readonly property color ink: prefs.contrast ? (light?"black":"white") : light ? "#111932" : "#F4F6FF"
    readonly property color muted: prefs.contrast ? (light?"black":"white") : light ? "#445776" : "#B0BDD3"
    readonly property int gap: 16
    readonly property color border: prefs.contrast ? (light?"black":"white") : light ? "#C6D2E3" : "#26334B"
    readonly property color focus: light ? "#3430B0" : "#A5B4FC"
    readonly property color shadow: light ? "#100E3050" : "#35000000"
    readonly property int radius: 13
    readonly property int small: 12
    readonly property int body: 14
    readonly property int heading: 19
    readonly property int compact: 1060
    readonly property int narrow: 920
    readonly property int hover: reduced ? 0 : 140
    readonly property int counter: reduced ? 0 : 930
    readonly property int curve: Easing.OutCubic
    property bool reduced: prefs.motion!=="Standard" || Qt.styleHints.accessibility.motionPreference === Qt.ReducedMotion
    readonly property int duration: reduced ? 0 : 240
}
