.pragma library

var MAX_RAW_BYTES = 65536;
var MAX_NAME_LEN = 48;
var MAX_FW_LEN = 24;
var MAX_ERROR_LEN = 120;
var MIN_POLL_SEC = 15;
var MAX_POLL_SEC = 300;
var DEFAULT_POLL_SEC = 60;
var MAC_RE = /^([0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}$/;

var VALID_ANC_MODES = { anc: true, transparency: true, off: true };
var VALID_ANC_SCENES = { noisy: true, commuting: true, indoor: true, anti_wind: true, adaptive: true };
var VALID_EQ_PRESETS = {
  "default": true,
  "pop": true,
  "heavy_bass": true,
  "rock": true,
  "soft": true,
  "classic": true,
  "spatial": true,
  "game": true,
  "custom": true
};

var WRITE_CMDS = {
  "anc": true,
  "eq": true,
  "ldac": true,
  "multipoint": true,
  "sleep": true,
  "balance": true,
  "tone-volume": true,
  "auto-off": true,
  "keys": true
};

var listeners = [];
var leader = null;
var pendingCmds = [];
var running = false;
var activeMac = "";

var state = createEmptyState();

function createEmptyState() {
  return {
    hasSynced: false,
    deviceConnected: false,
    deviceError: "",
    mac: "",
    deviceName: "QCY Earbuds",
    firmware: "",
    batteryLeft: 0,
    batteryRight: 0,
    batteryCase: -1,
    leftCharging: false,
    rightCharging: false,
    caseCharging: false,
    ancMode: "off",
    ancScene: "indoor",
    ancStrength: 2,
    eqPreset: "default",
    ldacOn: false,
    multipointOn: false,
    sleepModeOn: false,
    balance: 50,
    toneVolume: 5,
    toneVolumeMax: 8,
    autoOffMin: 0,
    gameModeOn: false
  };
}

function clamp(value, min, max) {
  var n = Number(value);
  if (!isFinite(n)) return min;
  return Math.max(min, Math.min(max, n));
}

function neutralizeMarkup(value, maxLen, preserveNewlines) {
  var limit = maxLen === undefined || maxLen === null ? 120 : Math.max(1, Math.floor(Number(maxLen) || 120));
  var s = value === undefined || value === null ? "" : String(value);
  if (s.length > limit * 8) s = s.slice(0, limit * 8);

  s = s.replace(/\r\n?/g, "\n");
  s = s.replace(/[\x00-\x08\x0B-\x1F\x7F]/g, "");
  if (!preserveNewlines) s = s.replace(/\n+/g, " ");

  s = s.replace(/</g, "\u2039").replace(/>/g, "\u203A");

  if (preserveNewlines) {
    var lines = s.split("\n");
    var cleaned = [];
    for (var i = 0; i < lines.length; i++) {
      var line = lines[i].replace(/[ \t]+/g, " ").replace(/^\s+|\s+$/g, "");
      if (line.length > 0) cleaned.push(line);
    }
    s = cleaned.join("\n");
  } else {
    s = s.replace(/[ \t]+/g, " ").replace(/^\s+|\s+$/g, "");
  }

  if (s.length > limit) {
    s = s.slice(0, Math.max(1, limit - 1)).replace(/\s+$/, "") + "…";
  }
  return s;
}

function sanitizeMac(value) {
  if (typeof value !== "string") return "";
  var trimmed = value.trim();
  return MAC_RE.test(trimmed) ? trimmed.toUpperCase() : "";
}

function normalizeSettings(settings) {
  var s = settings && typeof settings === "object" && !Array.isArray(settings) ? settings : {};
  var showBattery = s.showBattery === undefined || s.showBattery === null
    ? true
    : s.showBattery !== false;
  var hideWhenDisconnected = s.hideWhenDisconnected === true;
  var pollRaw = Number(s.pollIntervalSec);
  var pollIntervalSec = isFinite(pollRaw)
    ? Math.round(clamp(pollRaw, MIN_POLL_SEC, MAX_POLL_SEC))
    : DEFAULT_POLL_SEC;
  var macAddress = sanitizeMac(s.macAddress);

  return {
    showBattery: showBattery,
    hideWhenDisconnected: hideWhenDisconnected,
    pollIntervalSec: pollIntervalSec,
    macAddress: macAddress
  };
}

function cmdKey(item) {
  var args = item && !Array.isArray(item) && item.args ? item.args : item;
  if (!args || args.length === 0) return "";
  return String(args[0]);
}

function isWriteCmd(args) {
  return Boolean(WRITE_CMDS[cmdKey(args)]);
}

function hasPendingCmd(key) {
  for (var i = 0; i < pendingCmds.length; i++) {
    if (cmdKey(pendingCmds[i]) === key) return true;
  }
  return false;
}

function isLeader(panel) {
  return leader === panel;
}

function isBusy() {
  return running;
}

function register(panel) {
  if (listeners.indexOf(panel) < 0) listeners.push(panel);
  if (!leader) leader = panel;
  if (state.hasSynced) {
    panel.syncFromStore(state);
  }
}

function unregister(panel) {
  listeners = listeners.filter(function(p) { return p !== panel; });
  if (leader === panel) {
    var wasRunning = running;
    running = false;
    activeMac = "";
    leader = listeners.length > 0 ? listeners[0] : null;
    if (leader) {
      if (wasRunning) {
        enqueue(["status"], leader);
      } else if (pendingCmds.length > 0) {
        drainNext();
      }
    }
  }
}

function broadcast() {
  for (var i = 0; i < listeners.length; i++) {
    listeners[i].syncFromStore(state);
  }
}

function setOptimistic(patch) {
  state.hasSynced = true;
  if (patch && typeof patch === "object") {
    var keys = Object.keys(patch);
    for (var i = 0; i < keys.length; i++) {
      state[keys[i]] = patch[keys[i]];
    }
  }
  broadcast();
}

function enqueue(args, runner, targetMac) {
  var pinnedMac = sanitizeMac(targetMac || "");
  if (isWriteCmd(args) && !pinnedMac) {
    return false;
  }
  if (!leader) leader = runner;
  if (running) {
    var slot = cmdKey(args);
    pendingCmds = pendingCmds.filter(function(c) { return cmdKey(c) !== slot; });
    pendingCmds.push({ args: args, mac: pinnedMac });
    return true;
  }
  running = true;
  activeMac = pinnedMac;
  leader.execCli(args, pinnedMac);
  return true;
}

function drainNext() {
  if (!leader || running || pendingCmds.length === 0) return;
  var next = pendingCmds.shift();
  running = true;
  activeMac = next.mac;
  leader.execCli(next.args, next.mac);
}

function parseStatusJson(raw) {
  if (typeof raw !== "string") return null;
  var trimmed = raw.trim();
  if (!trimmed || trimmed.length > MAX_RAW_BYTES) return null;

  var data;
  try {
    data = JSON.parse(trimmed);
  } catch (e) {
    return null;
  }
  if (!data || typeof data !== "object" || Array.isArray(data)) return null;

  var connected = Boolean(data.connected);
  var out = {
    connected: connected,
    error: data.error ? neutralizeMarkup(data.error, MAX_ERROR_LEN, false) : ""
  };
  if (!connected) return out;

  out.mac = sanitizeMac(data.mac);
  if (data.name) out.deviceName = neutralizeMarkup(data.name, MAX_NAME_LEN, false) || "QCY Earbuds";
  if (data.firmware !== undefined && data.firmware !== null) {
    out.firmware = neutralizeMarkup(data.firmware, MAX_FW_LEN, false);
  }

  if (data.battery && typeof data.battery === "object") {
    var b = data.battery;
    if (b.left !== null && b.left !== undefined) out.batteryLeft = Math.round(clamp(b.left, 0, 100));
    if (b.right !== null && b.right !== undefined) out.batteryRight = Math.round(clamp(b.right, 0, 100));
    out.batteryCase = (b.case === null || b.case === undefined) ? -1 : Math.round(clamp(b.case, 0, 100));
    out.leftCharging = Boolean(b.left_charging);
    out.rightCharging = Boolean(b.right_charging);
    out.caseCharging = Boolean(b.case_charging);
  }

  if (data.anc && typeof data.anc === "object") {
    var m = String(data.anc.mode || "").toLowerCase();
    if (VALID_ANC_MODES[m]) out.ancMode = m;
    if (data.anc.scene) {
      var sc = String(data.anc.scene).toLowerCase();
      if (VALID_ANC_SCENES[sc]) out.ancScene = sc;
    }
    if (data.anc.strength !== null && data.anc.strength !== undefined && m === "anc") {
      out.ancStrength = Math.round(clamp(data.anc.strength, 0, 2));
    }
  }

  if (data.eq && typeof data.eq === "object" && data.eq.preset) {
    var preset = String(data.eq.preset).toLowerCase();
    if (VALID_EQ_PRESETS[preset]) out.eqPreset = preset;
  }

  if (data.ldac !== undefined) out.ldacOn = Boolean(data.ldac);
  if (data.multipoint !== undefined) out.multipointOn = Boolean(data.multipoint);
  if (data.sleep_mode !== undefined) out.sleepModeOn = Boolean(data.sleep_mode);
  if (data.balance !== undefined && data.balance !== null) out.balance = Math.round(clamp(data.balance, 0, 100));
  if (data.tone_volume !== undefined && data.tone_volume !== null) {
    var tmax = data.tone_volume_max ? Math.round(clamp(data.tone_volume_max, 1, 16)) : 8;
    out.toneVolumeMax = tmax;
    out.toneVolume = Math.round(clamp(data.tone_volume, 0, tmax));
  }
  if (data.auto_off_min !== undefined && data.auto_off_min !== null) {
    out.autoOffMin = Math.round(clamp(data.auto_off_min, 0, 1440));
  }
  if (data.game_mode !== undefined) out.gameModeOn = Boolean(data.game_mode);

  return out;
}

function applySnapshot(raw) {
  var parsed = parseStatusJson(raw);
  if (!parsed) return;
  state.hasSynced = true;
  state.deviceConnected = parsed.connected;
  state.deviceError = parsed.error;
  if (!parsed.connected) {
    state.mac = "";
    broadcast();
    return;
  }

  if (parsed.mac) state.mac = parsed.mac;
  if (parsed.deviceName) state.deviceName = parsed.deviceName;
  if (parsed.firmware !== undefined) state.firmware = parsed.firmware;

  if (parsed.batteryLeft !== undefined) state.batteryLeft = parsed.batteryLeft;
  if (parsed.batteryRight !== undefined) state.batteryRight = parsed.batteryRight;
  if (parsed.batteryCase !== undefined) state.batteryCase = parsed.batteryCase;
  if (parsed.leftCharging !== undefined) state.leftCharging = parsed.leftCharging;
  if (parsed.rightCharging !== undefined) state.rightCharging = parsed.rightCharging;
  if (parsed.caseCharging !== undefined) state.caseCharging = parsed.caseCharging;

  if (!hasPendingCmd("anc")) {
    if (parsed.ancMode !== undefined) state.ancMode = parsed.ancMode;
    if (parsed.ancScene !== undefined) state.ancScene = parsed.ancScene;
    if (parsed.ancStrength !== undefined) state.ancStrength = parsed.ancStrength;
  }
  if (!hasPendingCmd("eq") && parsed.eqPreset !== undefined) state.eqPreset = parsed.eqPreset;
  if (!hasPendingCmd("ldac") && !hasPendingCmd("multipoint")) {
    if (parsed.ldacOn !== undefined) state.ldacOn = parsed.ldacOn;
    if (parsed.multipointOn !== undefined) state.multipointOn = parsed.multipointOn;
  }
  if (!hasPendingCmd("sleep") && parsed.sleepModeOn !== undefined) state.sleepModeOn = parsed.sleepModeOn;
  if (!hasPendingCmd("balance") && parsed.balance !== undefined) state.balance = parsed.balance;
  if (!hasPendingCmd("tone-volume")) {
    if (parsed.toneVolumeMax !== undefined) state.toneVolumeMax = parsed.toneVolumeMax;
    if (parsed.toneVolume !== undefined) state.toneVolume = parsed.toneVolume;
  }
  if (!hasPendingCmd("auto-off") && parsed.autoOffMin !== undefined) state.autoOffMin = parsed.autoOffMin;
  if (parsed.gameModeOn !== undefined) state.gameModeOn = parsed.gameModeOn;

  broadcast();
}

function finishExec(raw) {
  var prevMac = activeMac;
  running = false;
  activeMac = "";
  var parsed = parseStatusJson(raw);
  if (parsed && !parsed.connected && prevMac) {
    pendingCmds = pendingCmds.filter(function(c) { return c.mac !== prevMac; });
  }
  applySnapshot(raw);
  drainNext();
}

function markDisconnected() {
  state.hasSynced = true;
  state.deviceConnected = false;
  state.deviceError = "";
  state.mac = "";
  pendingCmds = [];
  broadcast();
}

function resetForTest() {
  listeners = [];
  leader = null;
  pendingCmds = [];
  running = false;
  activeMac = "";
  state = createEmptyState();
}
