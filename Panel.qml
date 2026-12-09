import QtQuick
import QtQuick.Controls
import Quickshell
import Quickshell.Io
import Quickshell.Bluetooth
import Quickshell.Services.Pipewire
import qs.Commons
import qs.Commons as Commons
import qs.Ui
import "Store.js" as Store

Panel {
  id: root

  moduleName: "io.github.rabiulrahat.qcy-buds"
  ipcTarget: "io.github.rabiulrahat.qcy-buds"
  manageIpc: false

  readonly property var normalizedSettings: Store.normalizeSettings(root.settings)
  readonly property bool showBattery: normalizedSettings.showBattery
  readonly property bool hideWhenDisconnected: normalizedSettings.hideWhenDisconnected
  readonly property int pollIntervalSec: normalizedSettings.pollIntervalSec
  readonly property string macOverride: normalizedSettings.macAddress

  readonly property color foreground: bar ? bar.foreground : Commons.Color.foreground
  readonly property color background: bar ? bar.background : Commons.Color.background
  readonly property color accent: Commons.Color.accent
  readonly property color urgent: bar ? bar.urgent : Commons.Color.urgent
  readonly property color dim: Qt.darker(foreground, 1.45)
  readonly property string fontFamily: bar ? bar.fontFamily : Style.font.family

  // Hardware state properties (also overridable via `omarchy agent look plugin --set`)
  property bool deviceConnected: false
  property string deviceError: ""
  property string deviceMac: ""
  property string deviceName: "QCY Earbuds"
  property string firmware: ""
  property int batteryLeft: 0
  property int batteryRight: 0
  property int batteryCase: -1
  property bool leftCharging: false
  property bool rightCharging: false
  property bool caseCharging: false
  property string ancMode: "off"
  property string ancScene: "indoor"
  property int ancStrength: 2
  property string eqPreset: "default"
  property bool ldacOn: false
  property bool multipointOn: false
  property bool sleepModeOn: false
  property int balance: 50
  property int toneVolume: 5
  property int toneVolumeMax: 8
  property int autoOffMin: 0

  readonly property int minBattery: {
    if (batteryLeft > 0 && batteryRight > 0) return Math.min(batteryLeft, batteryRight)
    return Math.max(batteryLeft, batteryRight)
  }
  readonly property bool isLowBattery: deviceConnected && minBattery > 0 && minBattery <= 20
  readonly property bool sceneHasStrength: ancMode === "anc" && (ancScene === "noisy" || ancScene === "commuting" || ancScene === "indoor")
  readonly property string safeDeviceName: Store.neutralizeMarkup(deviceName, Store.MAX_NAME_LEN, false) || strings.t("widget.title")
  readonly property string safeFirmware: Store.neutralizeMarkup(firmware, Store.MAX_FW_LEN, false) || "—"

  // Live Bluetooth / PipeWire presence without touching PwNode.properties
  readonly property var btDevices: Bluetooth.devices ? Bluetooth.devices.values : []
  readonly property var pwNodes: Pipewire.nodes ? Pipewire.nodes.values : []
  readonly property bool hasQcyBluetooth: {
    var targetMac = macOverride.toLowerCase()
    for (var i = 0; i < btDevices.length; i++) {
      var d = btDevices[i]
      if (!d || !d.connected) continue
      var addr = d.address ? String(d.address).toLowerCase() : ""
      var label = String(d.deviceName || d.name || "").toLowerCase()
      if (targetMac !== "") {
        if (addr === targetMac) return true
      } else if (label.indexOf("qcy") >= 0) {
        return true
      }
    }
    var targetUnder = targetMac.replace(/:/g, "_")
    for (var j = 0; j < pwNodes.length; j++) {
      var n = pwNodes[j]
      if (!n) continue
      var name = n.name ? String(n.name).toLowerCase() : ""
      var desc = n.description ? String(n.description).toLowerCase() : ""
      if (targetMac !== "") {
        if (name.indexOf(targetMac) >= 0 || name.indexOf(targetUnder) >= 0) return true
      } else if (name.indexOf("bluez_") === 0 && desc.indexOf("qcy") >= 0) {
        return true
      }
    }
    return false
  }

  visible: deviceConnected || !hideWhenDisconnected
  implicitWidth: visible ? button.implicitWidth : 0
  implicitHeight: visible ? button.implicitHeight : 0

  readonly property Item panelFlick: panel.loadedContent ? panel.loadedContent.panelFlick : null
  readonly property Item panelColumn: panel.loadedContent ? panel.loadedContent.panelColumn : null
  readonly property Item eqDropdownItem: panel.loadedContent ? panel.loadedContent.eqDropdownItem : null
  readonly property Item autoOffDropdownItem: panel.loadedContent ? panel.loadedContent.autoOffDropdownItem : null

  Commons.Translations {
    id: strings
    directory: Qt.resolvedUrl("i18n")
  }

  function ancSummaryText() {
    if (ancMode === "transparency") return strings.t("anc.label.transparency")
    if (ancMode === "off") return strings.t("anc.label.off")
    if (ancScene) return strings.t("anc.label.ancScene").arg(strings.t("anc.scene." + ancScene))
    return strings.t("anc.label.anc")
  }

  function formatPct(pct) {
    return pct >= 0 ? strings.t("widget.batteryPct").arg(Commons.I18n.formatNumber(pct)) : strings.t("widget.batteryUnknown")
  }

  function formatBalanceText(val) {
    var v = Math.round(val)
    if (v === 50) return strings.t("balance.center")
    if (v < 50) return strings.t("balance.left").arg(Commons.I18n.formatNumber(50 - v))
    return strings.t("balance.right").arg(Commons.I18n.formatNumber(v - 50))
  }

  readonly property string barLabelText: !showBattery || button.vertical || !deviceConnected || minBattery <= 0
    ? ""
    : Store.neutralizeMarkup(strings.t("widget.batteryPct").arg(Commons.I18n.formatNumber(minBattery)), 12, false)

  readonly property string barTooltipText: {
    if (!deviceConnected) return Store.neutralizeMarkup(strings.t("tooltip.disconnected"), 120, false)
    var lStr = formatPct(batteryLeft)
    var rStr = formatPct(batteryRight)
    var ancStr = ancSummaryText()
    var eqStr = strings.t("eq.preset." + eqPreset)
    var rawTip = batteryCase >= 0
      ? strings.t("tooltip.connectedWithCase").arg(safeDeviceName).arg(lStr).arg(rStr).arg(formatPct(batteryCase)).arg(ancStr).arg(eqStr)
      : strings.t("tooltip.connected").arg(safeDeviceName).arg(lStr).arg(rStr).arg(ancStr).arg(eqStr)
    return Store.neutralizeMarkup(rawTip, 180, false)
  }

  readonly property string heroMetaText: {
    if (!deviceConnected) return strings.t("widget.disconnected")
    var lStr = formatPct(batteryLeft)
    var rStr = formatPct(batteryRight)
    var text = batteryCase >= 0
      ? strings.t("widget.metaLineWithCase").arg(safeFirmware).arg(lStr).arg(rStr).arg(formatPct(batteryCase))
      : strings.t("widget.metaLine").arg(safeFirmware).arg(lStr).arg(rStr)
    return Store.neutralizeMarkup(text, 120, false)
  }

  function syncFromStore(st) {
    root.deviceConnected = st.deviceConnected
    root.deviceError = st.deviceError
    root.deviceMac = st.mac
    root.deviceName = st.deviceName
    root.firmware = st.firmware
    root.batteryLeft = st.batteryLeft
    root.batteryRight = st.batteryRight
    root.batteryCase = st.batteryCase
    root.leftCharging = st.leftCharging
    root.rightCharging = st.rightCharging
    root.caseCharging = st.caseCharging
    root.ancMode = st.ancMode
    root.ancScene = st.ancScene
    root.ancStrength = st.ancStrength
    root.eqPreset = st.eqPreset
    root.ldacOn = st.ldacOn
    root.multipointOn = st.multipointOn
    root.sleepModeOn = st.sleepModeOn
    root.balance = st.balance
    root.toneVolume = st.toneVolume
    root.toneVolumeMax = st.toneVolumeMax
    root.autoOffMin = st.autoOffMin
  }

  function execCli(args, targetMac) {
    var scriptPath = String(Qt.resolvedUrl("qcy_ctl_cli.py")).replace(/^file:\/\//, "")
    var cmd = ["python3", scriptPath, "--json"]
    var mac = Store.sanitizeMac(targetMac || "") || macOverride
    if (mac !== "") {
      cmd.push("--mac")
      cmd.push(mac)
    }
    for (var i = 0; i < args.length; i++) cmd.push(String(args[i]))
    ctlProc.outputBuffer = ""
    ctlProc.command = cmd
    ctlProc.running = true
  }

  function runCtl(args) {
    Store.enqueue(args, root, macOverride)
  }

  function runWrite(args, optimisticPatch) {
    var mac = Store.sanitizeMac(deviceMac || macOverride)
    if (!deviceConnected || mac === "") return false
    if (optimisticPatch) Store.setOptimistic(optimisticPatch)
    return Store.enqueue(args, root, mac)
  }

  function refresh() {
    runCtl(["status"])
  }

  function pollBattery() {
    runCtl(["battery"])
  }

  function setAncMode(mode) {
    if (mode === "off") {
      runWrite(["anc", "off"], { ancMode: "off" })
    } else if (mode === "transparency") {
      runWrite(["anc", "transparency"], { ancMode: "transparency" })
    } else {
      var sc = ancScene || "indoor"
      var st = ancStrength
      runWrite(["anc", sc, "--strength", String(st)], { ancMode: "anc", ancScene: sc, ancStrength: st })
    }
  }

  function setAncScene(scene) {
    var st = ancStrength
    runWrite(["anc", scene, "--strength", String(st)], { ancMode: "anc", ancScene: scene, ancStrength: st })
  }

  function setAncStrength(level) {
    var clamped = Math.max(0, Math.min(2, Math.round(level)))
    var sc = (ancScene === "noisy" || ancScene === "commuting" || ancScene === "indoor") ? ancScene : "indoor"
    runWrite(["anc", sc, "--strength", String(clamped)], { ancMode: "anc", ancScene: sc, ancStrength: clamped })
  }

  function cycleAnc() {
    if (!deviceConnected) {
      refresh()
      return
    }
    if (ancMode === "anc") setAncMode("transparency")
    else if (ancMode === "transparency") setAncMode("off")
    else setAncMode("anc")
  }

  function setEqPreset(name) {
    if (name === "custom") return
    runWrite(["eq", "preset", name], { eqPreset: name })
  }

  function setLdac(on) {
    if (ldacOn === on) return
    runWrite(["ldac", on ? "on" : "off"], { ldacOn: on, multipointOn: on ? false : multipointOn })
  }

  function setMultipoint(on) {
    if (multipointOn === on) return
    runWrite(["multipoint", on ? "on" : "off"], { multipointOn: on, ldacOn: on ? false : ldacOn })
  }

  function setSleepMode(on) {
    if (sleepModeOn === on) return
    runWrite(["sleep", on ? "on" : "off"], { sleepModeOn: on })
  }

  function setBalance(val) {
    var clamped = Math.max(0, Math.min(100, Math.round(val)))
    if (balance === clamped) return
    runWrite(["balance", String(clamped)], { balance: clamped })
  }

  function setToneVolume(val) {
    var clamped = Math.max(0, Math.min(toneVolumeMax, Math.round(val)))
    if (toneVolume === clamped) return
    runWrite(["tone-volume", String(clamped)], { toneVolume: clamped })
  }

  function setAutoOff(mins) {
    var clamped = Math.max(0, Math.round(Number(mins) || 0))
    if (autoOffMin === clamped) return
    runWrite(["auto-off", clamped === 0 ? "off" : String(clamped)], { autoOffMin: clamped })
  }

  // ---- Keyboard cursor -----------------------------------------------------
  property bool cursorActive: false
  property string cursorRow: "ancMode"

  readonly property var cursorRows: {
    if (!deviceConnected) return ["refresh"]
    var rows = ["ancMode"]
    if (ancMode === "anc") rows.push("ancScene")
    if (sceneHasStrength) rows.push("ancStrength")
    rows.push("eq", "balance", "ldac", "multipoint", "sleep", "toneVolume", "autoOff")
    return rows
  }
  onCursorRowsChanged: if (cursorRows.indexOf(cursorRow) < 0) cursorRow = cursorRows[0]

  function setCursor(key) {
    if ((eqDropdownItem && eqDropdownItem.popupOpen) || (autoOffDropdownItem && autoOffDropdownItem.popupOpen)) return
    cursorActive = true
    cursorRow = key
  }

  function moveCursor(dy) {
    var i = cursorRows.indexOf(cursorRow)
    if (i < 0) i = 0
    cursorRow = cursorRows[Math.max(0, Math.min(cursorRows.length - 1, i + dy))]
  }

  function adjustCursor(dx) {
    var on = dx > 0
    var modes = ["anc", "transparency", "off"]
    var scenes = ["noisy", "commuting", "indoor", "anti_wind", "adaptive"]
    switch (cursorRow) {
    case "ancMode": {
      var mi = Math.max(0, modes.indexOf(ancMode))
      setAncMode(modes[Math.max(0, Math.min(modes.length - 1, mi + dx))])
      break
    }
    case "ancScene": {
      var si = Math.max(0, scenes.indexOf(ancScene))
      setAncScene(scenes[Math.max(0, Math.min(scenes.length - 1, si + dx))])
      break
    }
    case "ancStrength": setAncStrength(ancStrength + dx); break
    case "balance": setBalance(balance + dx * 5); break
    case "ldac": setLdac(on); break
    case "multipoint": setMultipoint(on); break
    case "sleep": setSleepMode(on); break
    case "toneVolume": setToneVolume(toneVolume + dx); break
    }
  }

  function activateCursor() {
    switch (cursorRow) {
    case "refresh": refresh(); break
    case "ancMode": cycleAnc(); break
    case "eq": if (eqDropdownItem) eqDropdownItem.toggle(); break
    case "ldac": setLdac(!ldacOn); break
    case "multipoint": setMultipoint(!multipointOn); break
    case "sleep": setSleepMode(!sleepModeOn); break
    case "autoOff": if (autoOffDropdownItem) autoOffDropdownItem.toggle(); break
    }
  }

  function ensureCursorVisible(item) {
    if (!item || !panelFlick || !panelColumn) return
    var maxY = Math.max(0, panelFlick.contentHeight - panelFlick.height)
    if (maxY <= 0) return
    var margin = Style.space(6)
    var top = item.mapToItem(panelColumn, 0, 0).y
    var bottom = top + item.height
    if (top < panelFlick.contentY + margin) panelFlick.contentY = Math.max(0, Math.min(maxY, top - margin))
    else if (bottom > panelFlick.contentY + panelFlick.height - margin)
      panelFlick.contentY = Math.max(0, Math.min(maxY, bottom + margin - panelFlick.height))
  }

  ShellIpc {
    target: root.ipcTarget
    function open(): void { root.open() }
    function close(): void { root.close() }
    function show(): void { root.open() }
    function hide(): void { root.close() }
    function toggle(): void { root.toggle() }
    function refresh(): string {
      root.refresh()
      return "ok"
    }
    function cycleAnc(): string {
      root.cycleAnc()
      return "ok"
    }
  }

  Process {
    id: ctlProc
    property string outputBuffer: ""
    stdout: SplitParser {
      onRead: function(line) {
        ctlProc.outputBuffer += line
      }
    }
    onExited: {
      Store.finishExec(ctlProc.outputBuffer)
    }
  }

  Timer {
    id: hotplugDebounce
    interval: 500
    repeat: false
    onTriggered: root.refresh()
  }

  Timer {
    id: pollTimer
    interval: root.pollIntervalSec * 1000
    running: Store.isLeader(root) && root.deviceConnected
    repeat: true
    onTriggered: root.pollBattery()
  }

  onHasQcyBluetoothChanged: {
    if (!Store.isLeader(root)) return
    if (hasQcyBluetooth) {
      hotplugDebounce.restart()
    } else if (!Store.isBusy()) {
      hotplugDebounce.stop()
      Store.markDisconnected()
    }
  }

  onOpenedChanged: {
    if (opened) {
      cursorActive = false
      cursorRow = deviceConnected ? "ancMode" : "refresh"
      if (panelFlick) panelFlick.contentY = 0
      if (hasQcyBluetooth || deviceConnected) refresh()
    } else {
      if (eqDropdownItem) eqDropdownItem.close()
      if (autoOffDropdownItem) autoOffDropdownItem.close()
    }
  }

  Component.onCompleted: {
    Store.register(root)
    if (Store.isLeader(root) && hasQcyBluetooth) refresh()
  }
  Component.onDestruction: Store.unregister(root)

  BarIconButton {
    id: button
    anchors.fill: parent
    bar: root.bar
    text: root.deviceConnected ? "󱡏" : "󱡐"
    labelText: root.barLabelText
    active: root.isLowBattery
    tooltipText: root.barTooltipText
    onPressed: function(mouseButton) {
      if (mouseButton === Qt.RightButton) root.cycleAnc()
      else if (mouseButton === Qt.MiddleButton) root.refresh()
      else root.toggle()
    }
  }

  readonly property int rowInset: Style.space(6)
  readonly property int rowHeight: Style.space(30)
  readonly property int panelWidth: panel.fittedContentWidth(Style.space(380))
  readonly property int controlColumn: Math.round((panelWidth - rowInset * 2) * 0.58)

  component Txt: Text {
    textFormat: Text.PlainText
    color: root.foreground
    font.family: root.fontFamily
    font.pixelSize: Style.font.body
    elide: Text.ElideRight
  }

  component Segmented: Row {
    id: seg

    property var options: []
    property string value: ""
    property bool hasCursor: false
    property real fontSize: Style.font.bodySmall
    property real padY: Style.space(4)
    readonly property int chipWidth: options.length > 0
      ? Math.floor((width - spacing * (options.length - 1)) / options.length)
      : 0

    signal picked(string value)
    signal chipHovered(int index)

    spacing: Style.spacing.sm

    Repeater {
      model: seg.options

      delegate: Button {
        required property var modelData
        required property int index
        width: index === seg.options.length - 1
          ? seg.width - (seg.chipWidth + seg.spacing) * index
          : seg.chipWidth
        text: modelData.label
        selected: modelData.value === seg.value
        hasCursor: seg.hasCursor && selected
        bordered: true
        horizontalPadding: Style.spacing.xs
        verticalPadding: seg.padY
        foreground: root.foreground
        background: root.background
        accent: root.accent
        fontFamily: root.fontFamily
        fontSize: seg.fontSize
        onClicked: seg.picked(modelData.value)
        onHovered: function(isHovered) { if (isHovered) seg.chipHovered(index) }
      }
    }
  }

  component SettingRow: CursorSurface {
    id: row

    property string rowKey: ""
    property string label: ""
    property string hint: ""
    property bool clickable: false
    property int controlWidth: root.controlColumn
    default property alias control: slot.data

    signal activated()

    width: parent ? parent.width : 0
    implicitHeight: root.rowHeight
    foreground: root.foreground
    accent: root.accent
    hasCursor: root.cursorActive && root.cursorRow === rowKey
    onHasCursorChanged: if (hasCursor) root.ensureCursorVisible(row)

    MouseArea {
      anchors.fill: parent
      enabled: row.clickable
      cursorShape: row.clickable ? Qt.PointingHandCursor : Qt.ArrowCursor
      onClicked: row.activated()
    }

    Txt {
      anchors.left: parent.left
      anchors.leftMargin: root.rowInset
      anchors.right: slot.left
      anchors.rightMargin: Style.space(8)
      anchors.verticalCenter: parent.verticalCenter
      text: row.label
    }

    Item {
      id: slot
      anchors.right: parent.right
      anchors.rightMargin: root.rowInset
      anchors.top: parent.top
      anchors.bottom: parent.bottom
      width: row.controlWidth
    }

    HoverHandler {
      id: rowHover
      onHoveredChanged: if (hovered) root.setCursor(row.rowKey)
    }

    PanelToolTip {
      visible: row.hint !== "" && rowHover.hovered
      text: Store.neutralizeMarkup(row.hint, 180, false)
      fontFamily: root.fontFamily
    }
  }

  component SwitchRow: SettingRow {
    id: switchRow

    property bool checked: false

    clickable: true

    ToggleSwitch {
      anchors.right: parent.right
      anchors.verticalCenter: parent.verticalCenter
      checked: switchRow.checked
      interactive: false
      trackHeight: Style.space(20)
      foreground: root.foreground
      accent: root.accent
    }
  }

  component DropdownRow: SettingRow {
    id: dropRow

    property alias options: rowDropdown.options
    property string value: ""
    readonly property alias popupOpen: rowDropdown.popupOpen
    function open() { rowDropdown.open() }
    function close() { rowDropdown.close() }
    function toggle() { rowDropdown.toggle() }

    signal picked(string value)

    FontMetrics {
      id: dropMetrics
      font.family: root.fontFamily
      font.pixelSize: Style.font.body
    }

    readonly property int widestOptionWidth: {
      var widest = 0
      for (var i = 0; i < options.length; i++) {
        var o = options[i]
        var lbl = (o && typeof o === "object") ? String(o.label) : String(o)
        widest = Math.max(widest, Math.ceil(dropMetrics.advanceWidth(lbl)))
      }
      return widest
    }

    controlWidth: Math.min(
      root.controlColumn,
      widestOptionWidth
        + Math.ceil(dropMetrics.advanceWidth("󰅀"))
        + Style.spacing.controlPaddingX * 2
        + Style.spacing.md
        + Style.space(4)
    )

    Dropdown {
      id: rowDropdown
      anchors.left: parent.left
      anchors.right: parent.right
      anchors.verticalCenter: parent.verticalCenter
      showLabel: false
      rowHeight: Style.space(26)
      popupRowHeight: Style.space(26)
      foreground: root.foreground
      background: root.background
      accent: root.accent
      fontFamily: root.fontFamily
      hasCursor: dropRow.hasCursor
      onHovered: function(h) { if (h) root.setCursor(dropRow.rowKey) }
      onChanged: function(v) { dropRow.picked(v) }
      onPopupOpenChanged: {
        if (!popupOpen && root.opened && panel.loadedContent) panel.loadedContent.forceActiveFocus()
      }

      Binding {
        target: rowDropdown
        property: "value"
        value: dropRow.value
      }
    }
  }

  component SliderRow: SettingRow {
    id: sliderRow

    property alias value: rowSlider.value
    property alias minimum: rowSlider.minimum
    property alias maximum: rowSlider.maximum
    property alias step: rowSlider.step
    property alias tickCount: rowSlider.tickCount
    property string displayValue: String(Math.round(rowSlider.liveValue))
    readonly property alias liveValue: rowSlider.liveValue

    signal committed(real value)
    signal resetRequested()

    PanelSlider {
      id: rowSlider
      bar: root.bar
      anchors.left: parent.left
      anchors.right: rowValue.left
      anchors.rightMargin: Style.space(6)
      anchors.verticalCenter: parent.verticalCenter
      minimum: 0
      maximum: 100
      step: 5
      integer: true
      onReleased: function(v) { sliderRow.committed(Math.round(v)) }
      onRightClicked: sliderRow.resetRequested()
    }

    Txt {
      id: rowValue
      anchors.right: parent.right
      anchors.verticalCenter: parent.verticalCenter
      width: Style.space(48)
      horizontalAlignment: Text.AlignRight
      text: sliderRow.displayValue
      color: root.dim
      font.pixelSize: Style.font.caption
      font.bold: true
    }
  }

  component SectionTitle: PanelSectionHeader {
    foreground: root.foreground
    fontFamily: root.fontFamily
    bottomPadding: Style.space(4)
  }

  KeyboardPanel {
    id: panel
    anchorItem: button
    owner: root
    bar: root.bar
    open: root.opened
    focusTarget: panel.loadedContent
    contentWidth: root.panelWidth
    contentHeight: panel.fittedContentHeight(panel.loadedContentHeight, Style.space(760))

    content: PanelKeyCatcher {
      id: keyCatcher
      property alias panelFlick: panelFlick
      property alias panelColumn: column
      property alias eqDropdownItem: eqRow
      property alias autoOffDropdownItem: autoOffRow
      blocked: eqRow.popupOpen || autoOffRow.popupOpen
      implicitHeight: column.implicitHeight
      anchors.fill: parent
      onMoveRequested: function(dx, dy) {
        if (!root.cursorActive) { root.cursorActive = true; return }
        if (dy !== 0) root.moveCursor(dy)
        else if (dx !== 0) root.adjustCursor(dx)
      }
      onActivateRequested: if (root.cursorActive) root.activateCursor()
      onCloseRequested: root.close()
      onTabRequested: function(direction) { root.switchPanel(direction) }
      onTextKey: function(t) {
        if (t === "r" || t === "R") root.refresh()
      }

      Flickable {
        id: panelFlick
        anchors.fill: parent
        contentWidth: width
        contentHeight: column.implicitHeight
        clip: true
        boundsBehavior: Flickable.StopAtBounds
        flickableDirection: Flickable.VerticalFlick
        interactive: contentHeight > height && !keyCatcher.blocked
        ScrollBar.vertical: ScrollBar { policy: panelFlick.interactive ? ScrollBar.AsNeeded : ScrollBar.AlwaysOff }

        Column {
          id: column
          width: panelFlick.width
          spacing: Style.space(10)

          PanelHero {
            width: parent.width
            title: root.safeDeviceName
            meta: root.heroMetaText
            detail: root.deviceConnected ? root.ancSummaryText() : ""
            foreground: root.foreground
            fontFamily: root.fontFamily
            iconComponent: Component {
              Text {
                textFormat: Text.PlainText
                text: root.deviceConnected ? "󱡏" : "󱡐"
                color: root.isLowBattery ? root.urgent : root.foreground
                font.family: root.fontFamily
                font.pixelSize: Style.font.display
              }
            }
            trailingControl: Component {
              PanelActionButton {
                iconText: "󰑐"
                tooltipText: strings.t("widget.refresh")
                foreground: root.foreground
                fontFamily: root.fontFamily
                hasCursor: !root.deviceConnected && root.cursorActive && root.cursorRow === "refresh"
                onHovered: function(h) { if (h && !root.deviceConnected) root.setCursor("refresh") }
                onClicked: root.refresh()
              }
            }
          }

          Txt {
            visible: root.deviceError !== ""
            width: parent.width
            wrapMode: Text.WordWrap
            elide: Text.ElideNone
            text: root.deviceError
            color: root.urgent
            font.pixelSize: Style.font.caption
          }

          Txt {
            visible: !root.deviceConnected
            width: parent.width
            wrapMode: Text.WordWrap
            elide: Text.ElideNone
            text: strings.t("widget.disconnectedHint")
            color: root.dim
            font.pixelSize: Style.font.bodySmall
          }

          PanelSeparator {
            visible: root.deviceConnected
            foreground: root.foreground
          }

          Column {
            visible: root.deviceConnected
            width: parent.width
            spacing: Style.space(6)

            SectionTitle { text: strings.t("section.anc") }

            Segmented {
              x: root.rowInset
              width: parent.width - root.rowInset * 2
              padY: Style.spacing.controlPaddingY
              hasCursor: root.cursorActive && root.cursorRow === "ancMode"
              value: root.ancMode
              options: [
                { value: "anc", label: strings.t("anc.anc") },
                { value: "transparency", label: strings.t("anc.transparency") },
                { value: "off", label: strings.t("anc.off") }
              ]
              onPicked: function(v) { root.setAncMode(v) }
              onChipHovered: root.setCursor("ancMode")
            }

            Segmented {
              visible: root.ancMode === "anc"
              x: root.rowInset
              width: parent.width - root.rowInset * 2
              padY: Style.space(3)
              hasCursor: root.cursorActive && root.cursorRow === "ancScene"
              value: root.ancScene
              options: [
                { value: "noisy", label: strings.t("anc.scene.noisy") },
                { value: "commuting", label: strings.t("anc.scene.commuting") },
                { value: "indoor", label: strings.t("anc.scene.indoor") },
                { value: "anti_wind", label: strings.t("anc.scene.anti_wind") },
                { value: "adaptive", label: strings.t("anc.scene.adaptive") }
              ]
              onPicked: function(v) { root.setAncScene(v) }
              onChipHovered: root.setCursor("ancScene")
            }

            Segmented {
              visible: root.sceneHasStrength
              x: root.rowInset
              width: parent.width - root.rowInset * 2
              padY: Style.space(3)
              hasCursor: root.cursorActive && root.cursorRow === "ancStrength"
              value: String(root.ancStrength)
              options: [
                { value: "0", label: strings.t("anc.strength.low") },
                { value: "1", label: strings.t("anc.strength.medium") },
                { value: "2", label: strings.t("anc.strength.high") }
              ]
              onPicked: function(v) { root.setAncStrength(Number(v)) }
              onChipHovered: root.setCursor("ancStrength")
            }
          }

          PanelSeparator {
            visible: root.deviceConnected
            foreground: root.foreground
          }

          Column {
            visible: root.deviceConnected
            width: parent.width
            spacing: Style.space(2)

            SectionTitle { text: strings.t("section.sound") }

            DropdownRow {
              id: eqRow
              rowKey: "eq"
              label: strings.t("eq.label")
              value: root.eqPreset
              options: {
                var opts = [
                  { value: "default", label: strings.t("eq.preset.default") },
                  { value: "pop", label: strings.t("eq.preset.pop") },
                  { value: "heavy_bass", label: strings.t("eq.preset.heavy_bass") },
                  { value: "rock", label: strings.t("eq.preset.rock") },
                  { value: "soft", label: strings.t("eq.preset.soft") },
                  { value: "classic", label: strings.t("eq.preset.classic") },
                  { value: "spatial", label: strings.t("eq.preset.spatial") },
                  { value: "game", label: strings.t("eq.preset.game") }
                ]
                if (root.eqPreset === "custom") {
                  opts.push({ value: "custom", label: strings.t("eq.preset.custom") })
                }
                return opts
              }
              onPicked: function(v) { root.setEqPreset(v) }
            }

            SliderRow {
              rowKey: "balance"
              label: strings.t("balance.label")
              minimum: 0
              maximum: 100
              step: 5
              tickCount: 3
              value: root.balance
              displayValue: root.formatBalanceText(liveValue)
              onCommitted: function(v) { root.setBalance(v) }
              onResetRequested: root.setBalance(50)
            }
          }

          PanelSeparator {
            visible: root.deviceConnected
            foreground: root.foreground
          }

          Column {
            visible: root.deviceConnected
            width: parent.width
            spacing: Style.space(2)

            SectionTitle { text: strings.t("section.device") }

            SwitchRow {
              rowKey: "ldac"
              label: strings.t("device.ldac")
              hint: strings.t("device.ldacHint")
              checked: root.ldacOn
              onActivated: root.setLdac(!root.ldacOn)
            }

            SwitchRow {
              rowKey: "multipoint"
              label: strings.t("device.multipoint")
              hint: strings.t("device.multipointHint")
              checked: root.multipointOn
              onActivated: root.setMultipoint(!root.multipointOn)
            }

            SwitchRow {
              rowKey: "sleep"
              label: strings.t("device.sleep")
              hint: strings.t("device.sleepHint")
              checked: root.sleepModeOn
              onActivated: root.setSleepMode(!root.sleepModeOn)
            }

            SliderRow {
              rowKey: "toneVolume"
              label: strings.t("device.toneVolume")
              minimum: 0
              maximum: root.toneVolumeMax
              step: 1
              tickCount: root.toneVolumeMax + 1
              value: root.toneVolume
              displayValue: Commons.I18n.formatNumber(Math.round(liveValue)) + "/" + Commons.I18n.formatNumber(root.toneVolumeMax)
              onCommitted: function(v) { root.setToneVolume(v) }
            }

            DropdownRow {
              id: autoOffRow
              rowKey: "autoOff"
              label: strings.t("device.autoOff")
              value: String(root.autoOffMin)
              options: {
                var opts = [
                  { value: "0", label: strings.t("autoOff.0") },
                  { value: "15", label: strings.t("autoOff.15") },
                  { value: "30", label: strings.t("autoOff.30") },
                  { value: "60", label: strings.t("autoOff.60") },
                  { value: "90", label: strings.t("autoOff.90") }
                ]
                var cur = String(root.autoOffMin)
                if (cur !== "0" && cur !== "15" && cur !== "30" && cur !== "60" && cur !== "90") {
                  opts.push({ value: cur, label: cur + " min" })
                }
                return opts
              }
              onPicked: function(v) { root.setAutoOff(Number(v)) }
            }
          }
        }
      }
    }
  }
}
