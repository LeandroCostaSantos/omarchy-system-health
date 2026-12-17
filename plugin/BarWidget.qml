import QtQuick
import QtQuick.Layouts
import Quickshell
import Quickshell.Io
import qs.Commons
import qs.Commons as Commons
import qs.Ui
import "Model.js" as Model

BarWidget {
  id: root
  moduleName: "leandro.system-health"
  implicitWidth: button.implicitWidth
  implicitHeight: button.implicitHeight

  property bool popupOpen: false
  property bool previewHot: false
  property var telemetry: null
  property bool collecting: false
  property real prevCpuTotal: 0
  property real prevCpuIdle: 0
  property real sessionWh: 0
  property real lastSampleMs: 0
  property bool rgbBusy: false
  property string rgbFeedback: ""
  property string activeRgbPreset: ""
  property bool rgbComponentsOpen: false
  property string selectedRgbTarget: "all"
  property string lastRgbHex: ""

  // Energy tariff editor state
  property bool energySettingsOpen: false
  property bool energySaving: false
  property string energyFeedback: ""
  property string draftTariffName: "Standard Electricity"
  property string draftCurrencyCode: "USD"
  property string draftCurrencySymbol: "$"
  property string draftCurrencySubunit: "¢"
  property string draftUnitRate: "0.16"
  property string draftStandingCharge: "0"
  property string draftBaseWatts: "35"
  property string draftPsuEffPct: "90"

  readonly property var currencyPresets: [
    { code: "USD", label: "USD $", symbol: "$", subunit: "¢", rate: "0.16", standing: "0" },
    { code: "EUR", label: "EUR €", symbol: "€", subunit: "c", rate: "0.30", standing: "0" },
    { code: "GBP", label: "GBP £", symbol: "£", subunit: "p", rate: "0.25", standing: "0.50" },
    { code: "BRL", label: "BRL R$", symbol: "R$", subunit: "", rate: "0.95", standing: "0" }
  ]

  readonly property var rgbTargets: [
    { id: "all", key: "rgb.target.all", icon: "󰏘" },
    { id: "aio", key: "rgb.target.aio", icon: "󰖌" },
    { id: "fans", key: "rgb.target.fans", icon: "󰈐" },
    { id: "ram", key: "rgb.target.ram", icon: "󰍛" },
    { id: "strimer", key: "rgb.target.strimer", icon: "󰟖" },
    { id: "mobo", key: "rgb.target.mobo", icon: "󰘚" },
    { id: "keyboard", key: "rgb.target.keyboard", icon: "󰌵" }
  ]

  readonly property string pluginDir: Qt.resolvedUrl(".").toString().replace(/^file:\/\//, "")
  readonly property string collectScript: pluginDir + "scripts/collect.py"
  readonly property string rgbScript: pluginDir + "scripts/rgb.py"
  readonly property string configScript: pluginDir + "scripts/config.py"

  readonly property var cpuData: telemetry && telemetry.cpu ? telemetry.cpu : ({})
  readonly property var gpuData: telemetry && telemetry.gpu ? telemetry.gpu : null
  readonly property var memData: telemetry && telemetry.memory ? telemetry.memory : ({})
  readonly property var storageData: telemetry && telemetry.storage ? telemetry.storage : ({ disks: [], nvmes: [] })
  readonly property var coolingData: telemetry && telemetry.cooling ? telemetry.cooling : ({ openlinkhubOnline: false, hubCount: 0, channels: [] })
  readonly property var energyData: telemetry && telemetry.energy ? telemetry.energy : ({})

  readonly property string currencySymbol: energyData.currencySymbol ? String(energyData.currencySymbol) : "$"
  readonly property string currencySubunit: energyData.currencySubunit !== undefined ? String(energyData.currencySubunit) : "¢"
  readonly property real unitRateValue: energyData.unitRate !== undefined ? Number(energyData.unitRate) : 0.16

  readonly property bool isHot: previewHot || Model.isSystemHot(cpuData.tempC, gpuData ? gpuData.tempC : null, coolingData.liquidTempC)

  readonly property var rgbSwatches: [
    { key: "theme", hex: "", isTheme: true, labelKey: "rgb.theme" },
    { key: "FFFFFF", hex: "FFFFFF", isTheme: false, label: "White" },
    { key: "00E5FF", hex: "00E5FF", isTheme: false, label: "Cyan" },
    { key: "2979FF", hex: "2979FF", isTheme: false, label: "Blue" },
    { key: "9C4DFF", hex: "9C4DFF", isTheme: false, label: "Purple" },
    { key: "FF4081", hex: "FF4081", isTheme: false, label: "Pink" },
    { key: "FF3B30", hex: "FF3B30", isTheme: false, label: "Red" },
    { key: "FF9100", hex: "FF9100", isTheme: false, label: "Orange" },
    { key: "00E676", hex: "00E676", isTheme: false, label: "Green" }
  ]

  function close() {
    popupOpen = false
  }

  function fmtNum(value, decimals) {
    var n = Model.finiteOrNull(value)
    if (n === null) return "--"
    return Commons.I18n.formatNumber(n, decimals !== undefined ? decimals : 0)
  }

  function fmtMoney(amount, subDecimals) {
    return Model.formatCurrency(amount, root.currencySymbol, root.currencySubunit, Commons.I18n.formatNumber, subDecimals)
  }

  function tempColor(tempC, warnC, hotC) {
    var sev = Model.tempSeverity(tempC, warnC, hotC)
    if (sev === "hot") return Commons.Color.urgent
    if (sev === "warn") return Commons.Color.warning
    return Commons.Color.popups.text
  }

  function barColorForPct(pct) {
    var p = Model.clampPct(pct)
    if (p >= 90) return Commons.Color.urgent
    if (p >= 75) return Commons.Color.warning
    return Commons.Color.accent
  }

  function loadEnergyDraft() {
    draftTariffName = energyData.tariffName ? String(energyData.tariffName) : "Standard Electricity"
    draftCurrencyCode = energyData.currencyCode ? String(energyData.currencyCode) : "USD"
    draftCurrencySymbol = root.currencySymbol
    draftCurrencySubunit = root.currencySubunit
    draftUnitRate = String(root.unitRateValue)
    draftStandingCharge = String(energyData.standingChargePerDay !== undefined ? energyData.standingChargePerDay : 0)
    draftBaseWatts = String(energyData.baseW !== undefined ? energyData.baseW : 35)
    draftPsuEffPct = String(energyData.psuEffPct !== undefined ? energyData.psuEffPct : 90)
    energyFeedback = ""
  }

  function applyCurrencyPreset(preset) {
    draftCurrencyCode = preset.code
    draftCurrencySymbol = preset.symbol
    draftCurrencySubunit = preset.subunit
    draftUnitRate = preset.rate
    draftStandingCharge = preset.standing
    energyFeedback = ""
  }

  function saveEnergySettings() {
    if (configProc.running) return
    energySaving = true
    energyFeedback = ""
    configProc.command = [
      "python3",
      root.configScript,
      "set",
      draftTariffName.trim() || "Custom Tariff",
      draftCurrencyCode.trim() || "USD",
      draftCurrencySymbol.trim() || "$",
      draftCurrencySubunit.trim(),
      draftUnitRate.trim() || "0",
      draftStandingCharge.trim() || "0",
      draftBaseWatts.trim() || "35",
      draftPsuEffPct.trim() || "90"
    ]
    configProc.running = true
  }

  function barLabelText() {
    var cpuT = Model.finiteOrNull(cpuData.tempC)
    var gpuT = gpuData ? Model.finiteOrNull(gpuData.tempC) : null
    var cpuStr = cpuT !== null ? (Commons.I18n.formatNumber(Math.round(cpuT), 0) + "°") : "--°"
    var gpuStr = gpuT !== null ? (Commons.I18n.formatNumber(Math.round(gpuT), 0) + "°") : ""

    if (root.bar && root.bar.vertical) {
      return gpuStr ? (cpuStr + "\n" + gpuStr) : cpuStr
    }
    if (gpuStr) {
      return "󰻠 " + cpuStr + " · 󰢮 " + gpuStr
    }
    return "󰻠 " + cpuStr
  }

  function buildTooltipText() {
    if (!telemetry) return Model.neutralizeMarkup(strings.t("tooltip.loading"))
    var cpuUse = fmtNum(cpuData.usagePct, 0)
    var cpuT = fmtNum(cpuData.tempC, 0)
    var gpuUse = gpuData ? fmtNum(gpuData.usagePct, 0) : "--"
    var gpuT = gpuData ? fmtNum(gpuData.tempC, 0) : "--"
    var ramPct = fmtNum(memData.pct, 0)
    var wallW = fmtNum(energyData.wallW, 0)
    var cph = fmtMoney(energyData.costPerHour || 0, 2)
    var raw = strings.t("tooltip.summary")
      .arg(cpuUse).arg(cpuT)
      .arg(gpuUse).arg(gpuT)
      .arg(ramPct).arg(wallW).arg(cph)
    return Model.neutralizeMarkup(raw, 160)
  }

  function refresh() {
    if (collectProc.running) return
    collecting = true
    collectProc.command = [
      "python3",
      root.collectScript,
      String(Math.floor(root.prevCpuTotal)),
      String(Math.floor(root.prevCpuIdle))
    ]
    collectProc.running = true
  }

  function runRgb(args, presetKey) {
    if (rgbProc.running) return
    rgbBusy = true
    activeRgbPreset = presetKey
    rgbFeedback = strings.t("rgb.applying")
    rgbProc.command = ["python3", root.rgbScript].concat(args)
    rgbProc.running = true
  }

  function runCoolingProfile(profileName) {
    if (rgbProc.running) return
    rgbBusy = true
    rgbFeedback = strings.t("cooling.profile") + ": " + profileName
    rgbProc.command = ["python3", root.rgbScript, "speed", profileName]
    rgbProc.running = true
  }

  Component.onCompleted: {
    Qt.callLater(refresh)
  }

  onPopupOpenChanged: {
    if (popupOpen) refresh()
    else energySettingsOpen = false
  }

  Commons.Translations {
    id: strings
    directory: Qt.resolvedUrl("i18n")
  }

  Timer {
    id: pollTimer
    interval: root.popupOpen ? 2000 : 5000
    repeat: true
    running: root.visible && (!root.bar || !root.bar.sessionLocked)
    onTriggered: root.refresh()
  }

  Timer {
    id: feedbackClearTimer
    interval: 3000
    repeat: false
    onTriggered: root.rgbFeedback = ""
  }

  Timer {
    id: energyFeedbackTimer
    interval: 2500
    repeat: false
    onTriggered: root.energyFeedback = ""
  }

  Process {
    id: collectProc
    stdout: StdioCollector {
      waitForEnd: true
      onStreamFinished: {
        root.collecting = false
        var raw = String(text || "").trim()
        if (!raw) return
        try {
          var parsed = Model.safeTelemetry(JSON.parse(raw))
          if (!parsed) return
          var nowMs = Date.now()
          if (root.lastSampleMs > 0 && parsed.energy && parsed.energy.wallW > 0) {
            root.sessionWh = Model.accumulateSessionWh(root.sessionWh, parsed.energy.wallW, nowMs - root.lastSampleMs)
          }
          root.lastSampleMs = nowMs
          if (parsed.cpu && parsed.cpu.statTotal > 0) {
            root.prevCpuTotal = parsed.cpu.statTotal
            root.prevCpuIdle = parsed.cpu.statIdle
          }
          root.telemetry = parsed
        } catch (e) {
          // Keep last valid telemetry on malformed output.
        }
      }
    }
    onExited: {
      root.collecting = false
    }
  }

  Process {
    id: rgbProc
    stdout: StdioCollector {
      waitForEnd: true
      onStreamFinished: {
        root.rgbBusy = false
        var raw = String(text || "").trim()
        try {
          var res = JSON.parse(raw)
          root.rgbFeedback = (res && res.ok) ? strings.t("rgb.applied") : strings.t("rgb.error")
        } catch (e) {
          root.rgbFeedback = strings.t("rgb.error")
        }
        feedbackClearTimer.restart()
        if (root.popupOpen) Qt.callLater(root.refresh)
      }
    }
    onExited: {
      root.rgbBusy = false
    }
  }

  Process {
    id: configProc
    stdout: StdioCollector {
      waitForEnd: true
      onStreamFinished: {
        root.energySaving = false
        var raw = String(text || "").trim()
        try {
          var res = JSON.parse(raw)
          if (res && res.ok) {
            root.energyFeedback = strings.t("energy.saved")
            root.energySettingsOpen = false
            Qt.callLater(root.refresh)
          } else {
            root.energyFeedback = strings.t("energy.invalid")
          }
        } catch (e) {
          root.energyFeedback = strings.t("energy.invalid")
        }
        energyFeedbackTimer.restart()
      }
    }
    onExited: {
      root.energySaving = false
    }
  }

  WidgetButton {
    id: button
    anchors.fill: parent
    bar: root.bar
    text: root.barLabelText()
    active: root.isHot
    tooltipText: root.popupOpen ? "" : root.buildTooltipText()

    onPressed: function(mouseButton) {
      if (mouseButton === Qt.RightButton) {
        root.refresh()
      } else if (mouseButton === Qt.MiddleButton) {
        if (root.bar) root.bar.run("omarchy-launch-tui btop")
      } else {
        root.popupOpen = !root.popupOpen
      }
    }
  }

  component MetricBar: Rectangle {
    id: barRoot
    property real percent: 0
    property color fillColor: Commons.Color.accent

    width: parent ? parent.width : Style.space(200)
    height: Style.space(5)
    radius: height / 2
    color: Qt.rgba(Commons.Color.popups.text.r, Commons.Color.popups.text.g, Commons.Color.popups.text.b, 0.14)

    Rectangle {
      height: parent.height
      width: Math.max(parent.height, parent.width * (Model.clampPct(barRoot.percent) / 100.0))
      radius: parent.radius
      color: barRoot.fillColor
      visible: barRoot.percent > 0.5

      Behavior on width {
        NumberAnimation { duration: Style.duration(180); easing.type: Easing.OutCubic }
      }
      Behavior on color {
        ColorAnimation { duration: Style.duration(180); easing.type: Easing.OutCubic }
      }
    }
  }

  component ConfigField: Column {
    id: fieldRoot
    property string label: ""
    property string value: ""
    property int maxLength: 32
    signal edited(string newValue)

    onValueChanged: {
      if (input.text !== value) input.text = value
    }

    spacing: Style.space(2)

    PlainText {
      width: parent.width
      text: fieldRoot.label
      font.pixelSize: Style.font.caption
      color: Commons.Color.muted
    }

    Rectangle {
      width: parent.width
      height: Style.space(26)
      radius: Style.cornerRadius
      color: Qt.rgba(Commons.Color.popups.text.r, Commons.Color.popups.text.g, Commons.Color.popups.text.b, input.activeFocus ? 0.12 : 0.06)
      border.width: 1
      border.color: input.activeFocus
        ? Commons.Color.accent
        : Qt.rgba(Commons.Color.popups.text.r, Commons.Color.popups.text.g, Commons.Color.popups.text.b, 0.18)

      TextInput {
        id: input
        anchors.fill: parent
        anchors.leftMargin: Style.space(6)
        anchors.rightMargin: Style.space(6)
        verticalAlignment: TextInput.AlignVCenter
        color: Commons.Color.popups.text
        selectionColor: Commons.Color.accent
        selectedTextColor: Commons.Color.background
        font.family: Style.font.family
        font.pixelSize: Style.font.caption
        maximumLength: fieldRoot.maxLength
        clip: true
        selectByMouse: true
        Component.onCompleted: text = fieldRoot.value
        onTextEdited: fieldRoot.edited(text)
        onAccepted: root.saveEnergySettings()
      }
    }
  }

  PopupCard {
    id: popup
    anchorItem: root
    bar: root.bar
    owner: root
    open: root.popupOpen
    contentWidth: popup.fittedContentWidth(Style.space(420))
    contentHeight: popup.fittedContentHeight(flick.contentHeight, popup.availableCardHeight)

    Flickable {
      id: flick
      anchors.fill: parent
      contentWidth: width
      contentHeight: contentColumn.implicitHeight
      clip: true
      interactive: contentHeight > height

      Column {
        id: contentColumn
        width: flick.width
        spacing: Style.space(9)

        // Header
        RowLayout {
          width: parent.width
          spacing: Style.space(6)

          PlainText {
            text: "󰓅"
            font.pixelSize: Style.font.subtitle
            color: root.isHot ? Commons.Color.urgent : Commons.Color.accent
          }

          PlainText {
            Layout.fillWidth: true
            text: strings.t("title")
            font.pixelSize: Style.font.subtitle
            font.bold: true
          }

          Button {
            iconText: "󰑐"
            iconSpinning: root.collecting
            tooltipText: Model.neutralizeMarkup(strings.t("action.refresh"))
            horizontalPadding: Style.space(6)
            verticalPadding: Style.space(4)
            onClicked: root.refresh()
          }

          Button {
            text: strings.t("action.btop")
            fontSize: Style.font.caption
            horizontalPadding: Style.space(7)
            verticalPadding: Style.space(4)
            bordered: true
            onClicked: {
              root.close()
              if (root.bar) root.bar.run("omarchy-launch-tui btop")
            }
          }

          Button {
            visible: !!root.coolingData.openlinkhubOnline
            text: strings.t("action.openlinkhub")
            fontSize: Style.font.caption
            horizontalPadding: Style.space(7)
            verticalPadding: Style.space(4)
            bordered: true
            onClicked: {
              root.close()
              if (root.bar) root.bar.run("xdg-open http://127.0.0.1:27003")
            }
          }
        }

        PanelSeparator { foreground: Commons.Color.popups.text }

        // Section 1: CPU & GPU
        PanelSectionHeader {
          text: strings.t("section.compute")
          foreground: Commons.Color.popups.text
        }

        Column {
          width: parent.width
          spacing: Style.space(4)

          RowLayout {
            width: parent.width
            spacing: Style.space(6)

            PlainText {
              text: "󰻠"
              color: Commons.Color.accent
            }
            PlainText {
              Layout.fillWidth: true
              text: root.cpuData.model || strings.t("label.cpu")
              font.bold: true
            }
            PlainText {
              text: root.fmtNum(root.cpuData.usagePct, 0) + "%"
              color: Qt.darker(Commons.Color.popups.text, 1.2)
            }
            PlainText {
              text: root.fmtNum(root.cpuData.tempC, 1) + "°C"
              font.bold: true
              color: root.tempColor(root.cpuData.tempC, Model.CPU_WARN_C, Model.CPU_HOT_C)
            }
            PlainText {
              visible: Model.finiteOrNull(root.cpuData.powerW) !== null
              text: root.fmtNum(root.cpuData.powerW, 1) + "W"
              font.pixelSize: Style.font.caption
              color: Commons.Color.muted
            }
          }

          MetricBar {
            percent: root.cpuData.usagePct || 0
            fillColor: root.barColorForPct(root.cpuData.usagePct || 0)
          }

          PlainText {
            width: parent.width
            font.pixelSize: Style.font.caption
            color: Commons.Color.muted
            text: {
              var parts = []
              var ccds = root.cpuData.ccds || []
              for (var i = 0; i < ccds.length; i++) {
                parts.push(ccds[i].label + " " + root.fmtNum(ccds[i].tempC, 1) + "°C")
              }
              if (Model.finiteOrNull(root.cpuData.load1) !== null) {
                parts.push("Load " + root.fmtNum(root.cpuData.load1, 2))
              }
              return parts.join("  ·  ")
            }
            visible: text !== ""
          }
        }

        Column {
          width: parent.width
          spacing: Style.space(4)
          visible: root.gpuData !== null

          RowLayout {
            width: parent.width
            spacing: Style.space(6)

            PlainText {
              text: "󰢮"
              color: Commons.Color.accent
            }
            PlainText {
              Layout.fillWidth: true
              text: (root.gpuData && root.gpuData.name) ? root.gpuData.name : strings.t("label.gpu")
              font.bold: true
            }
            PlainText {
              text: root.gpuData ? (root.fmtNum(root.gpuData.usagePct, 0) + "%") : "--%"
              color: Qt.darker(Commons.Color.popups.text, 1.2)
            }
            PlainText {
              text: root.gpuData ? (root.fmtNum(root.gpuData.tempC, 1) + "°C") : "--°C"
              font.bold: true
              color: root.tempColor(root.gpuData ? root.gpuData.tempC : null, Model.GPU_WARN_C, Model.GPU_HOT_C)
            }
            PlainText {
              visible: root.gpuData && Model.finiteOrNull(root.gpuData.powerW) !== null
              text: root.gpuData ? (root.fmtNum(root.gpuData.powerW, 1) + "W") : ""
              font.pixelSize: Style.font.caption
              color: Commons.Color.muted
            }
          }

          MetricBar {
            percent: root.gpuData ? (root.gpuData.usagePct || 0) : 0
            fillColor: root.barColorForPct(root.gpuData ? (root.gpuData.usagePct || 0) : 0)
          }

          PlainText {
            width: parent.width
            font.pixelSize: Style.font.caption
            color: Commons.Color.muted
            text: {
              if (!root.gpuData) return ""
              var parts = [
                strings.t("label.vram") + " " + root.fmtNum(root.gpuData.vramUsedGiB, 1) + " / " + root.fmtNum(root.gpuData.vramTotalGiB, 0) + " GiB (" + root.fmtNum(root.gpuData.vramPct, 0) + "%)"
              ]
              if (Model.finiteOrNull(root.gpuData.fanPct) !== null) {
                parts.push(strings.t("label.fan") + " " + root.fmtNum(root.gpuData.fanPct, 0) + "%")
              }
              return parts.join("  ·  ")
            }
          }
        }

        PanelSeparator { foreground: Commons.Color.popups.text }

        // Section 2: Memory & Storage
        PanelSectionHeader {
          text: strings.t("section.memoryStorage")
          foreground: Commons.Color.popups.text
        }

        Column {
          width: parent.width
          spacing: Style.space(4)

          RowLayout {
            width: parent.width
            spacing: Style.space(6)

            PlainText {
              text: "󰍛"
              color: Commons.Color.accent
            }
            PlainText {
              Layout.fillWidth: true
              text: {
                var base = strings.t("label.ram")
                if (!root.memData.physicalGB) return base
                var suffix = root.memData.memType ? (" " + root.memData.memType) : ""
                return base + " (" + root.fmtNum(root.memData.physicalGB, 0) + " GB" + suffix + ")"
              }
              font.bold: true
            }
            PlainText {
              text: root.fmtNum(root.memData.usedGiB, 1) + " / " + root.fmtNum(root.memData.totalGiB, 1) + " GiB"
            }
            PlainText {
              text: root.fmtNum(root.memData.pct, 0) + "%"
              font.bold: true
              color: root.barColorForPct(root.memData.pct || 0)
            }
          }

          MetricBar {
            percent: root.memData.pct || 0
            fillColor: root.barColorForPct(root.memData.pct || 0)
          }

          PlainText {
            width: parent.width
            font.pixelSize: Style.font.caption
            color: Commons.Color.muted
            text: {
              var parts = []
              if (Model.finiteOrNull(root.memData.swapTotalGiB) > 0) {
                parts.push(strings.t("label.swap") + " " + root.fmtNum(root.memData.swapUsedGiB, 1) + " / " + root.fmtNum(root.memData.swapTotalGiB, 0) + " GiB")
              }
              var dimms = root.memData.dimms || []
              for (var i = 0; i < dimms.length; i++) {
                parts.push(dimms[i].label + " " + root.fmtNum(dimms[i].tempC, 1) + "°C")
              }
              return parts.join("  ·  ")
            }
            visible: text !== ""
          }

          PlainText {
            width: parent.width
            font.pixelSize: Style.font.caption
            color: Commons.Color.muted
            text: {
              var procs = root.memData.topProcs || []
              if (procs.length === 0) return ""
              var parts = []
              for (var i = 0; i < procs.length; i++) {
                parts.push(procs[i].name + " " + root.fmtNum(procs[i].gib, 1) + "G")
              }
              return "Top: " + parts.join("  ·  ")
            }
            visible: text !== ""
          }
        }

        Column {
          width: parent.width
          spacing: Style.space(5)

          Repeater {
            model: root.storageData.disks || []
            delegate: Column {
              required property var modelData
              width: contentColumn.width
              spacing: Style.space(3)

              RowLayout {
                width: parent.width
                spacing: Style.space(6)

                PlainText {
                  text: "󰋊"
                  color: Commons.Color.accent
                }
                PlainText {
                  Layout.fillWidth: true
                  text: modelData.mount
                  font.bold: true
                }
                PlainText {
                  font.pixelSize: Style.font.caption
                  color: Qt.darker(Commons.Color.popups.text, 1.15)
                  text: root.fmtNum(modelData.usedGB, 0) + " / " + root.fmtNum(modelData.totalGB, 0) + " GB (" + root.fmtNum(modelData.pct, 0) + "%)"
                }
              }

              MetricBar {
                percent: modelData.pct || 0
                fillColor: root.barColorForPct(modelData.pct || 0)
              }
            }
          }

          PlainText {
            width: parent.width
            font.pixelSize: Style.font.caption
            color: Commons.Color.muted
            text: {
              var nvmes = root.storageData.nvmes || []
              var parts = []
              for (var i = 0; i < nvmes.length; i++) {
                parts.push(nvmes[i].name + " " + root.fmtNum(nvmes[i].tempC, 1) + "°C")
              }
              return parts.join("  ·  ")
            }
            visible: text !== ""
          }
        }

        PanelSeparator { foreground: Commons.Color.popups.text }

        // Section 3: Cooling & Fans
        RowLayout {
          width: parent.width
          spacing: Style.space(6)

          PanelSectionHeader {
            Layout.fillWidth: true
            text: strings.t("section.cooling")
            foreground: Commons.Color.popups.text
          }

          Row {
            visible: (root.coolingData.hubCount || 0) > 0
            spacing: Style.space(4)

            Repeater {
              model: [
                { id: "Quiet", key: "cooling.quiet" },
                { id: "Normal", key: "cooling.normal" },
                { id: "Performance", key: "cooling.performance" }
              ]
              delegate: Button {
                required property var modelData
                text: strings.t(modelData.key)
                fontSize: Style.font.caption
                horizontalPadding: Style.space(6)
                verticalPadding: Style.space(2)
                bordered: true
                selected: String(root.coolingData.activeProfile || "").toLowerCase() === modelData.id.toLowerCase()
                onClicked: root.runCoolingProfile(modelData.id)
              }
            }
          }
        }

        Column {
          width: parent.width
          spacing: Style.space(4)

          RowLayout {
            width: parent.width
            spacing: Style.space(6)
            visible: Model.finiteOrNull(root.coolingData.liquidTempC) !== null

            PlainText {
              text: "󰖌"
              color: Commons.Color.accent
            }
            PlainText {
              Layout.fillWidth: true
              text: strings.t("label.liquid")
              font.bold: true
            }
            PlainText {
              text: root.fmtNum(root.coolingData.liquidTempC, 1) + "°C"
              font.bold: true
              color: root.tempColor(root.coolingData.liquidTempC, Model.LIQUID_WARN_C, Model.LIQUID_HOT_C)
            }
          }

          Grid {
            width: parent.width
            columns: 2
            columnSpacing: Style.space(10)
            rowSpacing: Style.space(4)
            visible: (root.coolingData.channels || []).length > 0

            Repeater {
              model: root.coolingData.channels || []
              delegate: RowLayout {
                required property var modelData
                width: (contentColumn.width - Style.space(10)) / 2
                spacing: Style.space(5)

                PlainText {
                  text: modelData.isPump ? "󰖌" : "󰈐"
                  font.pixelSize: Style.font.caption
                  color: Commons.Color.accent
                }
                PlainText {
                  Layout.fillWidth: true
                  text: modelData.name
                  font.pixelSize: Style.font.caption
                }
                PlainText {
                  font.pixelSize: Style.font.caption
                  font.bold: true
                  text: {
                    var parts = []
                    if (Model.finiteOrNull(modelData.rpm) !== null) parts.push(root.fmtNum(modelData.rpm, 0) + " RPM")
                    if (Model.finiteOrNull(modelData.tempC) !== null) parts.push(root.fmtNum(modelData.tempC, 1) + "°C")
                    return parts.join(" · ")
                  }
                }
              }
            }
          }

          PlainText {
            width: parent.width
            visible: (root.coolingData.channels || []).length === 0
            font.pixelSize: Style.font.caption
            color: Commons.Color.muted
            wrapMode: Text.WordWrap
            text: root.coolingData.openlinkhubOnline ? strings.t("cooling.waitingHubs") : strings.t("cooling.offline")
          }
        }

        PanelSeparator { foreground: Commons.Color.popups.text }

        // Section 4: Configurable Live Energy
        RowLayout {
          width: parent.width
          spacing: Style.space(6)

          PanelSectionHeader {
            Layout.fillWidth: true
            text: strings.t("section.energy")
              .arg(root.energyData.tariffName || "Custom")
              .arg(Model.formatUnitRate(root.unitRateValue, root.currencySymbol, root.currencySubunit, Commons.I18n.formatNumber))
            foreground: Commons.Color.popups.text
          }

          PlainText {
            visible: root.energyFeedback !== ""
            text: root.energyFeedback
            font.pixelSize: Style.font.caption
            color: Commons.Color.accent
          }

          Button {
            iconText: "󰒓"
            iconSize: Style.font.caption
            tooltipText: Model.neutralizeMarkup(strings.t("energy.configure"))
            horizontalPadding: Style.space(6)
            verticalPadding: Style.space(2)
            bordered: true
            selected: root.energySettingsOpen
            onClicked: {
              if (!root.energySettingsOpen) root.loadEnergyDraft()
              root.energySettingsOpen = !root.energySettingsOpen
            }
          }
        }

        // Collapsible Energy Tariff Settings Card
        Rectangle {
          width: parent.width
          visible: root.energySettingsOpen
          implicitHeight: energyFormCol.implicitHeight + Style.space(16)
          radius: Style.cornerRadius
          color: Qt.rgba(Commons.Color.popups.text.r, Commons.Color.popups.text.g, Commons.Color.popups.text.b, 0.05)
          border.width: 1
          border.color: Qt.rgba(Commons.Color.popups.text.r, Commons.Color.popups.text.g, Commons.Color.popups.text.b, 0.14)

          Column {
            id: energyFormCol
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.top: parent.top
            anchors.margins: Style.space(8)
            spacing: Style.space(7)

            RowLayout {
              width: parent.width
              spacing: Style.space(4)

              PlainText {
                text: strings.t("energy.presets")
                font.pixelSize: Style.font.caption
                color: Commons.Color.muted
              }

              Item { Layout.fillWidth: true }

              Repeater {
                model: root.currencyPresets
                delegate: Button {
                  required property var modelData
                  text: modelData.label
                  fontSize: Style.font.caption
                  horizontalPadding: Style.space(6)
                  verticalPadding: Style.space(2)
                  bordered: true
                  selected: root.draftCurrencyCode === modelData.code
                  onClicked: root.applyCurrencyPreset(modelData)
                }
              }
            }

            RowLayout {
              width: parent.width
              spacing: Style.space(6)

              ConfigField {
                Layout.fillWidth: true
                label: strings.t("energy.field.tariff")
                value: root.draftTariffName
                maxLength: 48
                onEdited: function(v) { root.draftTariffName = v }
              }

              ConfigField {
                Layout.preferredWidth: Style.space(76)
                label: strings.t("energy.field.symbol")
                value: root.draftCurrencySymbol
                maxLength: 6
                onEdited: function(v) { root.draftCurrencySymbol = v }
              }
            }

            RowLayout {
              width: parent.width
              spacing: Style.space(6)

              ConfigField {
                Layout.fillWidth: true
                label: strings.t("energy.field.rate")
                value: root.draftUnitRate
                maxLength: 12
                onEdited: function(v) { root.draftUnitRate = v }
              }

              ConfigField {
                Layout.fillWidth: true
                label: strings.t("energy.field.standing")
                value: root.draftStandingCharge
                maxLength: 12
                onEdited: function(v) { root.draftStandingCharge = v }
              }
            }

            RowLayout {
              width: parent.width
              spacing: Style.space(6)

              ConfigField {
                Layout.fillWidth: true
                label: strings.t("energy.field.baseW")
                value: root.draftBaseWatts
                maxLength: 8
                onEdited: function(v) { root.draftBaseWatts = v }
              }

              ConfigField {
                Layout.fillWidth: true
                label: strings.t("energy.field.psuEff")
                value: root.draftPsuEffPct
                maxLength: 6
                onEdited: function(v) { root.draftPsuEffPct = v }
              }
            }

            RowLayout {
              width: parent.width
              spacing: Style.space(6)

              PlainText {
                Layout.fillWidth: true
                text: strings.t("energy.configHint")
                font.pixelSize: Style.font.caption
                color: Commons.Color.muted
              }

              Button {
                text: strings.t("energy.cancel")
                fontSize: Style.font.caption
                horizontalPadding: Style.space(8)
                verticalPadding: Style.space(3)
                bordered: true
                onClicked: root.energySettingsOpen = false
              }

              Button {
                text: strings.t("energy.save")
                fontSize: Style.font.caption
                horizontalPadding: Style.space(10)
                verticalPadding: Style.space(3)
                bordered: true
                selected: true
                onClicked: root.saveEnergySettings()
              }
            }
          }
        }

        Column {
          width: parent.width
          spacing: Style.space(5)

          RowLayout {
            width: parent.width
            spacing: Style.space(6)

            PlainText {
              text: "󰐥"
              color: Commons.Color.accent
            }
            PlainText {
              Layout.fillWidth: true
              text: strings.t("label.wallPower") + ": ~" + root.fmtNum(root.energyData.wallW, 0) + " W"
              font.bold: true
            }
            PlainText {
              text: root.fmtMoney(root.energyData.costPerHour || 0, 2) + "/h"
              font.bold: true
              color: Commons.Color.accent
            }
          }

          PlainText {
            width: parent.width
            font.pixelSize: Style.font.caption
            color: Commons.Color.muted
            text: strings.t("label.powerBreakdown")
              .arg(root.fmtNum(root.energyData.cpuW, 1))
              .arg(root.fmtNum(root.energyData.gpuW, 1))
              .arg(root.fmtNum(root.energyData.baseW, 0))
              .arg(root.fmtNum(root.energyData.psuEffPct, 0))
          }

          RowLayout {
            width: parent.width
            spacing: Style.space(6)

            Repeater {
              model: [
                {
                  titleKey: "label.perDay24",
                  value: root.fmtMoney(root.energyData.costDay24h || 0, 1)
                },
                {
                  titleKey: "label.perWeek247",
                  value: root.fmtMoney(root.energyData.costWeek247 || 0, 1)
                },
                {
                  titleKey: "label.perMonth247",
                  value: root.fmtMoney(root.energyData.costMonth247 || 0, 1)
                }
              ]
              delegate: Rectangle {
                required property var modelData
                Layout.fillWidth: true
                implicitHeight: projCol.implicitHeight + Style.space(10)
                radius: Style.cornerRadius
                color: Qt.rgba(Commons.Color.popups.text.r, Commons.Color.popups.text.g, Commons.Color.popups.text.b, 0.06)
                border.width: 1
                border.color: Qt.rgba(Commons.Color.popups.text.r, Commons.Color.popups.text.g, Commons.Color.popups.text.b, 0.12)

                Column {
                  id: projCol
                  anchors.centerIn: parent
                  spacing: Style.space(2)

                  PlainText {
                    anchors.horizontalCenter: parent.horizontalCenter
                    text: strings.t(modelData.titleKey)
                    font.pixelSize: Style.font.caption
                    color: Commons.Color.muted
                  }
                  PlainText {
                    anchors.horizontalCenter: parent.horizontalCenter
                    text: modelData.value
                    font.bold: true
                  }
                }
              }
            }
          }

          RowLayout {
            width: parent.width
            spacing: Style.space(6)

            PlainText {
              Layout.fillWidth: true
              font.pixelSize: Style.font.caption
              color: Commons.Color.muted
              text: {
                var sessCost = (root.sessionWh / 1000.0) * root.unitRateValue
                return strings.t("label.sessionEnergy")
                  .arg(root.fmtNum(root.sessionWh, 1))
                  .arg(root.fmtMoney(sessCost, 1))
              }
            }

            PlainText {
              visible: (root.energyData.standingChargePerDay || 0) > 0
              font.pixelSize: Style.font.caption
              color: Commons.Color.muted
              text: strings.t("label.standingCharge").arg(root.fmtMoney(root.energyData.standingChargePerDay || 0, 2))
            }
          }
        }

        PanelSeparator { foreground: Commons.Color.popups.text }

        // Section 5: RGB Lighting
        RowLayout {
          width: parent.width
          spacing: Style.space(6)

          PanelSectionHeader {
            Layout.fillWidth: true
            text: strings.t("section.rgb")
            foreground: Commons.Color.popups.text
          }

          PlainText {
            visible: root.rgbFeedback !== ""
            text: root.rgbFeedback
            font.pixelSize: Style.font.caption
            color: Commons.Color.accent
          }

          Button {
            text: root.selectedRgbTarget === "all"
              ? strings.t("rgb.components")
              : strings.t("rgb.target." + root.selectedRgbTarget)
            iconText: "󰏘"
            fontSize: Style.font.caption
            iconSize: Style.font.caption
            horizontalPadding: Style.space(7)
            verticalPadding: Style.space(2)
            bordered: true
            selected: root.rgbComponentsOpen || root.selectedRgbTarget !== "all"
            onClicked: root.rgbComponentsOpen = !root.rgbComponentsOpen
          }
        }

        Flow {
          width: parent.width
          spacing: Style.space(5)
          visible: root.rgbComponentsOpen

          Repeater {
            model: root.rgbTargets
            delegate: Button {
              required property var modelData
              text: strings.t(modelData.key)
              fontSize: Style.font.caption
              horizontalPadding: Style.space(7)
              verticalPadding: Style.space(3)
              bordered: true
              selected: root.selectedRgbTarget === modelData.id
              onClicked: root.selectedRgbTarget = modelData.id
            }
          }
        }

        Row {
          width: parent.width
          spacing: Style.space(7)

          Repeater {
            model: root.rgbSwatches
            delegate: Item {
              required property var modelData
              width: Style.space(24)
              height: Style.space(24)

              readonly property bool selectedSwatch: root.activeRgbPreset === modelData.key
              readonly property color swatchColor: modelData.isTheme ? Commons.Color.accent : ("#" + modelData.hex)

              Rectangle {
                anchors.fill: parent
                radius: width / 2
                color: "transparent"
                border.width: selectedSwatch || swatchMouse.containsMouse ? 2 : 1
                border.color: selectedSwatch
                  ? Commons.Color.popups.text
                  : Qt.rgba(Commons.Color.popups.text.r, Commons.Color.popups.text.g, Commons.Color.popups.text.b, swatchMouse.containsMouse ? 0.65 : 0.25)

                Rectangle {
                  anchors.fill: parent
                  anchors.margins: Style.space(3)
                  radius: width / 2
                  color: swatchColor
                }

                PlainText {
                  anchors.centerIn: parent
                  visible: modelData.isTheme
                  text: "󰏘"
                  font.pixelSize: Style.font.caption
                  color: Commons.Color.background
                }

                scale: swatchMouse.pressed ? 0.92 : 1.0
                Behavior on scale {
                  NumberAnimation { duration: Style.duration(140); easing.type: Easing.OutCubic }
                }
              }

              MouseArea {
                id: swatchMouse
                anchors.fill: parent
                hoverEnabled: true
                cursorShape: Qt.PointingHandCursor
                onClicked: {
                  if (modelData.isTheme) {
                    root.lastRgbHex = root.telemetry && root.telemetry.themeAccentHex ? root.telemetry.themeAccentHex : ""
                    root.runRgb(["theme", root.selectedRgbTarget], "theme")
                  } else {
                    root.lastRgbHex = modelData.hex
                    root.runRgb(["color", modelData.hex, root.selectedRgbTarget], modelData.key)
                  }
                }
              }
            }
          }
        }

        RowLayout {
          width: parent.width
          spacing: Style.space(6)

          Button {
            Layout.fillWidth: true
            iconText: "󰟖"
            text: strings.t("rgb.rainbow")
            fontSize: Style.font.caption
            bordered: true
            selected: root.activeRgbPreset === "rainbow"
            onClicked: root.runRgb(["effect", "rainbow", root.selectedRgbTarget], "rainbow")
          }

          Button {
            Layout.fillWidth: true
            iconText: "󰌵"
            text: strings.t("rgb.breathing")
            fontSize: Style.font.caption
            bordered: true
            selected: root.activeRgbPreset === "breathing"
            onClicked: {
              var args = ["effect", "breathing", root.selectedRgbTarget]
              if (root.lastRgbHex) args.push(root.lastRgbHex)
              root.runRgb(args, "breathing")
            }
          }

          Button {
            Layout.fillWidth: true
            iconText: "󰐥"
            text: strings.t("rgb.off")
            fontSize: Style.font.caption
            bordered: true
            selected: root.activeRgbPreset === "off"
            onClicked: root.runRgb(["off", root.selectedRgbTarget], "off")
          }
        }
      }
    }
  }
}
