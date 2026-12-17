.pragma library

var MAX_TEXT_LEN = 120
var CPU_WARN_C = 75
var CPU_HOT_C = 85
var GPU_WARN_C = 72
var GPU_HOT_C = 80
var LIQUID_WARN_C = 40
var LIQUID_HOT_C = 45

// Neutralize HTML/QML rich-text markup before passing dynamic text to any
// shared component (such as tooltips or notifications) whose textFormat we
// cannot force to Text.PlainText.
function neutralizeMarkup(value, maxLen) {
  var limit = maxLen > 0 ? maxLen : MAX_TEXT_LEN
  var text = String(value === undefined || value === null ? "" : value)
  text = text.replace(/[\x00-\x1f\x7f]+/g, " ")
  text = text.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
  text = text.replace(/\s+/g, " ").trim()
  if (text.length > limit) text = text.slice(0, limit - 1) + "…"
  return text
}

function clampPct(value) {
  var n = Number(value)
  if (!isFinite(n) || n < 0) return 0
  if (n > 100) return 100
  return n
}

function finiteOrNull(value) {
  if (value === null || value === undefined || value === "") return null
  var n = Number(value)
  return isFinite(n) ? n : null
}

function tempSeverity(tempC, warnThreshold, hotThreshold) {
  var n = finiteOrNull(tempC)
  if (n === null) return "normal"
  if (n >= hotThreshold) return "hot"
  if (n >= warnThreshold) return "warn"
  return "normal"
}

function isSystemHot(cpuTempC, gpuTempC, liquidTempC) {
  return tempSeverity(cpuTempC, CPU_WARN_C, CPU_HOT_C) === "hot"
    || tempSeverity(gpuTempC, GPU_WARN_C, GPU_HOT_C) === "hot"
    || tempSeverity(liquidTempC, LIQUID_WARN_C, LIQUID_HOT_C) === "hot"
}

function accumulateSessionWh(currentWh, wallWatts, elapsedMs) {
  var prev = Number(currentWh) || 0
  var w = finiteOrNull(wallWatts)
  var ms = Number(elapsedMs)
  if (w === null || w <= 0 || !isFinite(ms) || ms <= 0 || ms > 60000) return prev
  return prev + (w * (ms / 3600000.0))
}

function formatMajorCurrency(amount, symbol, decimals, formatNumberFn) {
  var n = Number(amount)
  if (!isFinite(n) || n < 0) n = 0
  var sym = String(symbol || "$")
  var d = decimals !== undefined ? decimals : 2
  var fmt = typeof formatNumberFn === "function"
    ? formatNumberFn
    : function(v, dec) { return Number(v).toFixed(dec) }
  var sep = sym.length > 1 ? " " : ""
  return sym + sep + fmt(n, d)
}

function formatCurrency(amount, symbol, subunit, formatNumberFn, subDecimals) {
  var n = Number(amount)
  if (!isFinite(n) || n < 0) n = 0
  var sub = String(subunit || "")
  var fmt = typeof formatNumberFn === "function"
    ? formatNumberFn
    : function(v, dec) { return Number(v).toFixed(dec) }
  if (sub !== "" && n < 1.0) {
    var d = subDecimals !== undefined ? subDecimals : 1
    return fmt(n * 100.0, d) + sub
  }
  return formatMajorCurrency(n, symbol, 2, fmt)
}

function formatUnitRate(unitRate, symbol, subunit, formatNumberFn) {
  var n = Number(unitRate)
  if (!isFinite(n) || n < 0) n = 0
  var sub = String(subunit || "")
  var fmt = typeof formatNumberFn === "function"
    ? formatNumberFn
    : function(v, dec) { return Number(v).toFixed(dec) }
  if (sub === "p" && n < 1.0) {
    return fmt(n * 100.0, 2) + sub
  }
  var decimals = Math.abs(Math.round(n * 100) - n * 100) > 0.01 ? 4 : 2
  return formatMajorCurrency(n, symbol, decimals, fmt)
}

function safeTelemetry(parsed) {
  if (!parsed || typeof parsed !== "object") return null
  return {
    cpu: parsed.cpu && typeof parsed.cpu === "object" ? parsed.cpu : {},
    gpu: parsed.gpu && typeof parsed.gpu === "object" ? parsed.gpu : null,
    memory: parsed.memory && typeof parsed.memory === "object" ? parsed.memory : {},
    storage: parsed.storage && typeof parsed.storage === "object" ? parsed.storage : { disks: [], nvmes: [] },
    cooling: parsed.cooling && typeof parsed.cooling === "object" ? parsed.cooling : { openlinkhubOnline: false, hubCount: 0, channels: [] },
    energy: parsed.energy && typeof parsed.energy === "object" ? parsed.energy : {},
    themeAccentHex: typeof parsed.themeAccentHex === "string" && /^[0-9a-fA-F]{6}$/.test(parsed.themeAccentHex)
      ? parsed.themeAccentHex.toUpperCase()
      : "00E5FF"
  }
}
