import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import vm from "node:vm";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
const storeSource = fs
  .readFileSync(path.join(here, "..", "Store.js"), "utf8")
  .replace(/^\s*\.pragma\s+library\s*/m, "");

const context = vm.createContext({
  console,
  Math,
  Number,
  String,
  Boolean,
  Array,
  Object,
  JSON,
  RegExp,
  isFinite
});
vm.runInContext(storeSource, context);

const Store = context;

// 1. Markup neutralization & bounded strings
const xss = '<img src="https://example.invalid/tracker"><b>QCY</b>\x00\x07\nBuds';
const safe = Store.neutralizeMarkup(xss, 48, false);
assert.ok(!safe.includes("<"), "must strip '<'");
assert.ok(!safe.includes(">"), "must strip '>'");
assert.ok(!safe.includes("\x00"), "must strip NUL");
assert.ok(!safe.includes("\n"), "must collapse newlines when preserveNewlines=false");
assert.ok(safe.includes("\u2039img"), "replaces < with single left-pointing angle quotation");

const oversized = "A".repeat(500);
assert.equal(Store.neutralizeMarkup(oversized, 48, false).length, 48);

// 2. Settings normalization and MAC validation
const badSettings = Store.normalizeSettings({
  showBattery: false,
  hideWhenDisconnected: true,
  pollIntervalSec: 9999,
  macAddress: "00:11:22:33:44:55; rm -rf /"
});
assert.equal(badSettings.showBattery, false);
assert.equal(badSettings.hideWhenDisconnected, true);
assert.equal(badSettings.pollIntervalSec, 300);
assert.equal(badSettings.macAddress, "");

const goodSettings = Store.normalizeSettings({
  macAddress: "00:11:22:aa:bb:cc"
});
assert.equal(goodSettings.macAddress, "00:11:22:AA:BB:CC");
assert.equal(goodSettings.pollIntervalSec, 60);

// 3. Parse status JSON (valid, malformed, oversized)
assert.equal(Store.parseStatusJson("not json"), null);
assert.equal(Store.parseStatusJson("{" + " ".repeat(70000) + "}"), null);

const samplePayload = JSON.stringify({
  connected: true,
  error: "",
  mac: "00:11:22:33:44:55",
  name: "QCY <b>MeloBuds</b> N20 Pro",
  firmware: "2.2.11",
  battery: {
    left: 105,
    right: 88,
    case: null,
    left_charging: true,
    right_charging: false,
    case_charging: false
  },
  anc: { mode: "anc", scene: "indoor", strength: 9 },
  eq: { preset: "rock" },
  ldac: true,
  multipoint: false,
  sleep_mode: true,
  balance: -20,
  tone_volume: 10,
  tone_volume_max: 8,
  auto_off_min: 30,
  game_mode: false
});

const parsed = Store.parseStatusJson(samplePayload);
assert.equal(parsed.connected, true);
assert.ok(!parsed.deviceName.includes("<"));
assert.equal(parsed.batteryLeft, 100);
assert.equal(parsed.batteryRight, 88);
assert.equal(parsed.batteryCase, -1);
assert.equal(parsed.ancMode, "anc");
assert.equal(parsed.ancScene, "indoor");
assert.equal(parsed.ancStrength, 2);
assert.equal(parsed.eqPreset, "rock");
assert.equal(parsed.ldacOn, true);
assert.equal(parsed.balance, 0);
assert.equal(parsed.toneVolume, 8);
assert.equal(parsed.autoOffMin, 30);

// 4. Command queue coalescing, target MAC pinning & pending-write preservation
Store.resetForTest();
const executed = [];
let syncedCount = 0;
const fakeRunner = {
  execCli(args, mac) {
    executed.push({ args, mac });
  },
  syncFromStore(st) {
    syncedCount += 1;
    this.lastState = Object.assign({}, st);
  }
};

Store.register(fakeRunner);
assert.equal(syncedCount, 0, "must not overwrite panel defaults before first sync");
assert.equal(Store.isBusy(), false);

// Unpinned write without a captured MAC must be rejected
assert.equal(Store.enqueue(["anc", "off"], fakeRunner), false);
assert.equal(executed.length, 0);

const targetMacA = "00:11:22:33:44:55";
const targetMacB = "00:11:22:33:44:66";
assert.equal(Store.enqueue(["anc", "indoor", "--strength", "1"], fakeRunner, targetMacA), true);
assert.equal(Store.isBusy(), true);
Store.enqueue(["balance", "40"], fakeRunner, targetMacA);
Store.enqueue(["balance", "65"], fakeRunner, targetMacA);
Store.enqueue(["anc", "off"], fakeRunner, targetMacA);
assert.equal(executed.length, 1);
assert.deepEqual(executed[0], { args: ["anc", "indoor", "--strength", "1"], mac: targetMacA });

// Even if an incoming snapshot switches to another device, queued writes keep their captured MAC
const otherDevicePayload = JSON.stringify(
  Object.assign(JSON.parse(samplePayload), { mac: targetMacB })
);
Store.setOptimistic({ ancMode: "off", balance: 65 });
Store.finishExec(otherDevicePayload);
assert.equal(Store.isBusy(), true);
assert.equal(fakeRunner.lastState.ancMode, "off");
assert.equal(fakeRunner.lastState.balance, 65);
assert.equal(executed.length, 2);
assert.deepEqual(executed[1], { args: ["balance", "65"], mac: targetMacA });

Store.finishExec(otherDevicePayload);
assert.equal(executed.length, 3);
assert.deepEqual(executed[2], { args: ["anc", "off"], mac: targetMacA });

// When a targeted write fails because the device disconnected, remaining queued writes for that MAC are dropped
Store.enqueue(["balance", "50"], fakeRunner, targetMacA);
Store.finishExec(JSON.stringify({ connected: false, error: "Target QCY earbuds disconnected", mac: targetMacA }));
assert.equal(Store.isBusy(), false);
assert.equal(fakeRunner.lastState.deviceConnected, false);
assert.equal(fakeRunner.lastState.mac, "");
assert.equal(executed.length, 3);

console.log("test_store.mjs: all assertions passed");
