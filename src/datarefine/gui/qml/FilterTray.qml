import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Panel {
    Flickable {
        anchors.fill: parent
        anchors.margins: 12
        clip: true
        contentHeight: fields.height
        ScrollBar.vertical: SlimBar {}
        Column {
            id: fields
            width: parent.width - 12
            spacing: 10
            Grid {
                id: boxes
                columns: view.small ? 2 : 3
                spacing: 8
                width: parent.width
                Repeater {
                    model: ["invoice", "stock", "description", "country", "start", "end"]
                    SearchBox {
                        required property int index
                        required property string modelData
                        width: (boxes.width + 8) / boxes.columns - 8
                        placeholderText: ["Invoice · exact", "Stock code · exact", "Description", "Country", "From YYYY-MM-DD", "Through YYYY-MM-DD"][index]
                        text: view.filters[modelData] || ""
                        onTextEdited: view.change(modelData, text)
                    }
                }
            }
            Flow {
                width: parent.width
                spacing: 6
                Choice {
                    text: view.filters.kind ? view.filters.kind.replace(/_/g, " ") : "Classification  ▾"
                    checked: !!view.filters.kind
                    onClicked: classMenu.open()
                    Popup {
                        id: classMenu
                        width: 280
                        parent: view
                        anchors.centerIn: parent
                        background: Panel {}
                        contentItem: Column {
                            Repeater {
                                model: [""].concat(view.kinds)
                                Choice {
                                    required property string modelData
                                    text: modelData.replace(/_/g, " ") || "All classifications"
                                    width: 254
                                    onClicked: {
                                        view.change("kind", modelData);
                                        classMenu.close();
                                    }
                                }
                            }
                        }
                    }
                }
                Repeater {
                    model: view.flagKeys
                    Choice {
                        required property int index
                        required property string modelData
                        text: view.flagLabels[index]
                        property var current: view.filters.flags || []
                        checked: current.includes(modelData)
                        onClicked: view.change("flags", checked ? current.filter(x => x !== modelData) : current.concat([modelData]))
                    }
                }
            }
        }
    }
}
