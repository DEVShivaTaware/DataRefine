import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ColumnLayout {
    id: shelf
    objectName: "shelf"
    property var chosen: null
    Shortcut { sequence:"Ctrl+F"; enabled:shelf.visible; onActivated:{shelf.reset();find.forceActiveFocus()} }
    property alias search: find.text
    property int category: 0
    property int order: 0
    property var groups: ["All", "Data quality", "Business analytics", "Database", "Visualizations", "Executive", "Pipeline & verification"]
    property var entries: (desk.state?.items || []).filter(x => (!category || x.group === groups[category]) && (x.title + " " + x.ext + " " + x.status).toLowerCase().includes(search.toLowerCase())).sort((a, b) => order === 1 ? b.size - a.size : order === 2 ? a.status.localeCompare(b.status) : a.title.localeCompare(b.title))
    function reset() {
        chosen = null;
        desk.output = null;
    }
    function select(key) {
        chosen = desk.state.items.find(x => x.key === key);
        if (!chosen)
            return;
        desk.output = null;
        if (!desktopPrefs.data.preview) return;
        if (["Verified", "Unverified"].includes(chosen.status))
            desk.request("open", {
                key: key
            });
        else
            desk.message = "Preview blocked • " + chosen.status;
    }
    spacing: 10
    Heading {
        Layout.fillWidth: true
        font.pixelSize: 13
        color: theme.muted
        text: "Pipeline snapshot   " + (desk.state?.time || "—") + "     •     Source   " + (desk.state?.dataset.slice(0, 14) || "—") + "…     •     Run   " + (desk.state?.run || "—")
        wrapMode: Text.WrapAnywhere
    }
    Flow {
        Layout.fillWidth: true
        spacing: 5
        Repeater {
            model: shelf.groups
            Choice {
                text: modelData
                checked: shelf.category === index
                onClicked: {
                    shelf.category = index;
                    shelf.reset();
                }
            }
        }
    }
    RowLayout {
        SearchBox {
            id: find
            Layout.fillWidth: true
            placeholderText: "Search title, format or verification status"
            onTextEdited: shelf.reset()
        }
        Choice {
            text: "Sort   ·   " + ["Name", "Size", "Status"][shelf.order]
            onClicked: shelf.order = (shelf.order + 1) % 3
        }
        Heading {
            text: shelf.entries.length + " entries"
            font.pixelSize: 14
        }
    }
    RowLayout {
        Layout.fillWidth: true
        Layout.fillHeight: true
        spacing: 12
        ListView {
            visible: !shelf.chosen || shelf.width > 810
            Layout.preferredWidth: shelf.chosen ? 310 : 550
            Layout.fillWidth: !shelf.chosen
            Layout.fillHeight: true
            clip: true
            spacing: 6
            reuseItems: true
            model: shelf.entries
            ScrollBar.vertical: SlimBar {}
            delegate: AbstractButton {
                id: entry
                required property var modelData
                width: ListView.view.width
                height: 76
                hoverEnabled: true
                Accessible.name: modelData.title + " " + modelData.status
                onClicked: shelf.select(modelData.key)
                background: Panel {
                    color: shelf.chosen?.key === entry.modelData.key ? theme.selected : entry.hovered ? theme.surface : theme.card
                    border.color: entry.visualFocus ? theme.secondary : theme.border
                }
                contentItem: Column {
                    padding: 11
                    spacing: 5
                    Heading {
                        width: parent.width - 22
                        text: entry.modelData.title
                        font.pixelSize: 15
                    }
                    Row {
                        spacing: 10
                        Heading {
                            font.pixelSize: 12
                            color: theme.muted
                            text: entry.modelData.ext + "    " + (entry.modelData.size / 1024).toFixed(1) + " KiB" + (entry.width > 540 ? "     /     " + entry.modelData.group : "")
                        }
                        Heading {
                            font.pixelSize: 12
                            text: entry.modelData.status
                            color: text === "Verified" ? theme.success : theme.warning
                        }
                    }
                }
            }
            Heading {
                anchors.centerIn: parent
                visible: !shelf.entries.length
                text: "No matching reports"
            }
        }
        ColumnLayout {
            visible: !!shelf.chosen
            Layout.fillWidth: true
            Layout.fillHeight: true
            RowLayout {
                Choice {
                    visible: !desktopPrefs.data.preview && ["Verified","Unverified"].includes(shelf.chosen?.status)
                    text:"Preview"
                    onClicked:desk.request("open",{key:shelf.chosen.key})
                }
                Choice {
                    text: "Back"
                    onClicked: {
                        shelf.reset();
                        desk.output = null;
                    }
                }
                Heading {
                    Layout.fillWidth: true
                    text: shelf.chosen?.title || ""
                    font.pixelSize: 16
                }
                Choice {
                    primary: true
                    text: "Export"
                    enabled: !!desk.output && !desk.running && shelf.chosen?.status === "Verified" && !desk.outdated
                    onClicked: desk.exportFile(shelf.chosen.ext)
                }
            }
            Heading {
                Layout.fillWidth: true
                font.pixelSize: 12
                color: theme.secondary
                text: (shelf.chosen?.generated ? shelf.chosen.generated + "   " : "") + (shelf.chosen?.status || "") + "    " + (shelf.chosen?.digest?.slice(0, 18) || "") + "     " + (desk.output?.more ? "First 100 rows" : "")
                wrapMode: Text.Wrap
            }
            Loader {
                Layout.fillWidth: true
                Layout.fillHeight: true
                sourceComponent: desk.output?.image ? picture : desk.output?.headers ? grid : plain
            }
        }
    }
    Heading {
        Layout.fillWidth: true
        font.pixelSize: 12
        color: theme.muted
        wrapMode: Text.Wrap
        text: "GBP   •   Local hashes check consistency. Unverified summaries have no trusted manifest entry. Refresh never runs the pipeline."
    }
    Component {
        id: grid
        DeskGrid {}
    }
    Component {
        id: plain
        Panel {
            Flickable {
                anchors.fill: parent
                anchors.margins: 14
                clip: true
                contentHeight: copy.height
                ScrollBar.vertical: SlimBar {}
                TextEdit {
                    id: copy
                    width: parent.width - 12
                    readOnly: true
                    selectByMouse: true
                    textFormat: TextEdit.PlainText
                    wrapMode: TextEdit.Wrap
                    font.pixelSize: 14
                    color: theme.ink
                    text: desk.output?.text || (desk.running ? "Loading preview…" : "Preview unavailable")
                }
            }
        }
    }
    Component {
        id: picture
        Flickable {
            clip: true
            property bool zoom: false
            contentWidth: img.width
            contentHeight: img.height
            ScrollBar.vertical: SlimBar {}
            ScrollBar.horizontal: SlimBar {}
            Image {
                id: img
                width: parent.parent.zoom ? sourceSize.width : parent.parent.width
                height: parent.parent.zoom ? sourceSize.height : parent.parent.height
                source: desk.output?.image || ""
                cache: false
                fillMode: Image.PreserveAspectFit
                TapHandler {
                    onTapped: img.parent.parent.zoom = !img.parent.parent.zoom
                }
            }
        }
    }
}
