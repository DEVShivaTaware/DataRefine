import QtQuick
import QtQuick.Controls

Column {
    width: parent.width
    spacing: 12
    Panel {
        width: parent.width
        height: 72
        Column {
            anchors.centerIn: parent
            spacing: 6
            Heading {
                anchors.horizontalCenter: parent.horizontalCenter
                font.pixelSize: page.compact ? 13 : 16
                color: theme.secondary
                text: "Customer ID     →     HMAC-SHA256     →     Pseudonymous key"
            }
            Heading {
                anchors.horizontalCenter: parent.horizontalCenter
                font.pixelSize: 12
                text: "Symbolic flow   ·   Linkable data is not anonymous"
                color: theme.muted
            }
        }
    }
    Heading {
        text: "Lineage   /   Verified stages"
        font.pixelSize: 16
    }
    Grid {
        width: parent.width
        columns: page.compact ? 2 : 5
        spacing: 8
        Repeater {
            model: page.snapshot?.lineage || []
            Panel {
                id: stage
                required property int index
                required property var modelData
                width: (parent.width + 8) / parent.columns - 8
                height: 94
                opacity: 0
                SequentialAnimation on opacity {
                    PauseAnimation {
                        duration: theme.reduced ? 0 : stage.index * 48
                    }
                    NumberAnimation {
                        to: 1
                        duration: theme.duration
                    }
                }
                Column {
                    anchors.centerIn: parent
                    width: parent.width - 20
                    spacing: 5
                    Heading {
                        text: String(stage.index + 1).padStart(2, "0") + (stage.index < 9 ? "  →" : "  ✓")
                        color: theme.secondary
                        font.pixelSize: 13
                    }
                    Heading {
                        text: stage.modelData[0]
                        width: parent.width
                        font.pixelSize: 14
                        minimumPixelSize: 10
                        fontSizeMode: Text.HorizontalFit
                    }
                    Heading {
                        text: stage.modelData[1]
                        width: parent.width
                        font.pixelSize: 12
                        color: theme.muted
                        minimumPixelSize: 10
                        fontSizeMode: Text.HorizontalFit
                    }
                }
            }
        }
    }
}
