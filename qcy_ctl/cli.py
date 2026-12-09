"""CLI entry point for controlling QCY MeloBuds N20 Pro over RFCOMM/RCSP."""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from typing import Any

from . import protocol
from .transport import QcyRfcommClient, discover_qcy_device


def _parse_bool_arg(value: str) -> bool:
    v = value.strip().lower()
    if v in ("on", "true", "1", "yes", "enable", "enabled"):
        return True
    if v in ("off", "false", "0", "no", "disable", "disabled"):
        return False
    raise argparse.ArgumentTypeError(f"Expected on|off, got {value!r}")


def _parse_auto_off_arg(value: str) -> int:
    v = value.strip().lower()
    if v in ("off", "disable", "disabled", "0"):
        return 0
    try:
        mins = int(v)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"Expected off or minutes integer, got {value!r}") from exc
    if mins < 0 or mins > 65534:
        raise argparse.ArgumentTypeError(f"Auto-off minutes out of range: {mins}")
    return mins


def _parse_gains_arg(value: str) -> list[float]:
    parts = [p.strip() for p in value.split(",") if p.strip()]
    try:
        gains = [float(p) for p in parts]
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"Invalid EQ gains list: {value!r}") from exc
    if len(gains) != len(protocol.CUSTOM_EQ_FREQS):
        raise argparse.ArgumentTypeError(
            f"Expected {len(protocol.CUSTOM_EQ_FREQS)} comma-separated gains (31..16k Hz), got {len(gains)}"
        )
    return gains


def _print_json(obj: dict[str, Any]) -> None:
    print(json.dumps(obj, ensure_ascii=False))


def _format_batt_side(pct: int | None, charging: bool) -> str:
    if pct is None:
        return "—"
    return f"{pct}%{' (charging)' if charging else ''}"


def _print_status_text(st: dict[str, Any]) -> None:
    batt = st["battery"]
    anc = st["anc"]
    eq = st["eq"]
    anc_desc = anc["mode"]
    if anc["mode"] == "anc" and anc.get("scene"):
        anc_desc = f"anc / {anc['scene']}"
        if anc["scene"] in protocol.ANC_SCENES_WITH_STRENGTH and anc.get("strength") is not None:
            anc_desc += f" (strength {anc['strength']})"
    auto_off = "off" if st["auto_off_min"] == 0 else f"{st['auto_off_min']} min"
    print(f"{st['name']} ({st['mac']})  fw {st['firmware'] or 'unknown'}")
    print(
        f"Battery:   L {_format_batt_side(batt['left'], batt['left_charging'])}  "
        f"R {_format_batt_side(batt['right'], batt['right_charging'])}  "
        f"Case {_format_batt_side(batt['case'], batt['case_charging'])}"
    )
    print(f"ANC:       {anc_desc}")
    print(f"EQ:        {eq['preset']} (master {eq['master_db']:+.2f} dB, {len(eq['bands'])} bands)")
    print(
        f"Audio:     LDAC={'on' if st['ldac'] else 'off'}  "
        f"Multipoint={'on' if st['multipoint'] else 'off'}  "
        f"Balance={st['balance']}/100  "
        f"Game={'on' if st['game_mode'] else 'off'}"
    )
    print(
        f"Device:    TouchLock={'on' if st['sleep_mode'] else 'off'}  "
        f"ToneVol={st['tone_volume']}/{st['tone_volume_max']}  "
        f"AutoOff={auto_off}"
    )


def _build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--mac", default=argparse.SUPPRESS, help="Target Bluetooth MAC address (default: auto-discover)")
    common.add_argument("--json", action="store_true", default=argparse.SUPPRESS, help="Output machine-readable JSON")

    parser = argparse.ArgumentParser(
        prog="qcy-ctl",
        description="Control QCY MeloBuds N20 Pro via RFCOMM/RCSP",
        parents=[common],
    )

    sub = parser.add_subparsers(dest="cmd")

    p_status = sub.add_parser("status", parents=[common], help="Show full earbud status")
    p_status.add_argument("--include-keys", action="store_true", help="Also read touch key mappings")

    sub.add_parser("battery", parents=[common], help="Read battery and ANC state quickly")
    sub.add_parser("info", parents=[common], help="Show RCSP target info and firmware version")

    p_anc = sub.add_parser("anc", parents=[common], help="Show or set ANC / Transparency / Off")
    p_anc.add_argument(
        "mode",
        nargs="?",
        choices=["off", "transparency", "anc", "noisy", "commuting", "indoor", "anti_wind", "adaptive"],
        help="ANC mode or scene",
    )
    p_anc.add_argument("--strength", help="ANC strength for noisy/commuting/indoor (low|medium|high|0|1|2)")

    p_eq = sub.add_parser("eq", parents=[common], help="Show or set EQ")
    eq_sub = p_eq.add_subparsers(dest="eq_cmd")
    eq_sub.add_parser("presets", parents=[common], help="List available factory presets")
    p_eq_preset = eq_sub.add_parser("preset", parents=[common], help="Apply a factory EQ preset")
    p_eq_preset.add_argument("name", choices=list(protocol.EQ_PRESET_NAMES))
    p_eq_custom = eq_sub.add_parser("custom", parents=[common], help="Apply custom 10-band EQ (31..16k Hz, -8..+8 dB)")
    p_eq_custom.add_argument("gains", type=_parse_gains_arg, help="10 comma-separated dB gains")

    p_ldac = sub.add_parser("ldac", parents=[common], help="Toggle LDAC codec (auto-disables multipoint when enabling)")
    p_ldac.add_argument("state", type=_parse_bool_arg, metavar="on|off")
    p_ldac.add_argument(
        "--no-reconnect",
        action="store_true",
        help="Skip automatic Bluetooth reconnect after radio restart",
    )

    p_mp = sub.add_parser("multipoint", parents=[common], help="Toggle Multipoint dual-device (auto-disables LDAC when enabling)")
    p_mp.add_argument("state", type=_parse_bool_arg, metavar="on|off")
    p_mp.add_argument(
        "--no-reconnect",
        action="store_true",
        help="Skip automatic Bluetooth reconnect after radio restart",
    )

    p_sleep = sub.add_parser("sleep", parents=[common], help="Toggle sleep mode (touch lock)")
    p_sleep.add_argument("state", type=_parse_bool_arg, metavar="on|off")

    p_bal = sub.add_parser("balance", parents=[common], help="Set left/right sound balance (0..100, 50=center)")
    p_bal.add_argument("value", type=int)

    p_tone = sub.add_parser("tone-volume", parents=[common], help="Set prompt tone volume (0..8)")
    p_tone.add_argument("value", type=int)

    p_off = sub.add_parser("auto-off", parents=[common], help="Set auto power-off timer (off or minutes)")
    p_off.add_argument("minutes", type=_parse_auto_off_arg)

    p_keys = sub.add_parser("keys", parents=[common], help="Show or remap touch controls")
    keys_sub = p_keys.add_subparsers(dest="keys_cmd")
    p_kset = keys_sub.add_parser("set", parents=[common], help="Set a touch gesture action")
    p_kset.add_argument("gesture", choices=list(protocol.KEY_GESTURES))
    p_kset.add_argument("action", choices=list(protocol.KEY_ACTIONS))

    return parser


def _toggle_exclusive_feature(
    client: QcyRfcommClient,
    *,
    target_cmd: int,
    other_cmd: int,
    enabled: bool,
    prefer_ldac: bool,
    auto_reconnect: bool,
    dev_name: str,
    use_json: bool,
) -> int:
    """Toggle mutually exclusive LDAC/Multipoint and reclaim BT after radio restart."""
    if enabled:
        other_raw = client.read_qcy(other_cmd)
        if other_raw and protocol.decode_zero_off(other_raw):
            client.write_qcy(other_cmd, protocol.encode_zero_off(False))
            time.sleep(0.2)
    try:
        client.write_qcy(target_cmd, protocol.encode_zero_off(enabled))
    except OSError:
        if not (auto_reconnect and client.reconnect_after_radio_restart(prefer_ldac=False)):
            raise
        client.write_qcy(target_cmd, protocol.encode_zero_off(enabled))

    if auto_reconnect:
        if not client.reconnect_after_radio_restart(prefer_ldac=prefer_ldac):
            msg = (
                "Earbuds restarted after toggle; failed to reconnect laptop "
                "(check if phone grabbed the connection)"
            )
            if use_json:
                _print_json({"connected": False, "error": msg, "mac": client.mac})
                return 0
            print(f"Error: {msg}", file=sys.stderr)
            return 1
    else:
        time.sleep(0.1)

    st = client.read_status(fallback_name=dev_name)
    if use_json:
        _print_json(st)
    else:
        _print_status_text(st)
    return 0


def _handle_command(args: argparse.Namespace, client: QcyRfcommClient, dev_name: str) -> int:
    cmd = args.cmd or "status"
    use_json = bool(getattr(args, "json", False))

    if cmd == "status":
        st = client.read_status(include_keys=getattr(args, "include_keys", False), fallback_name=dev_name)
        if use_json:
            _print_json(st)
        else:
            _print_status_text(st)
        return 0

    if cmd == "battery":
        data = client.read_battery()
        if use_json:
            _print_json({
                "connected": True,
                "error": "",
                "mac": client.mac,
                "name": dev_name,
                "battery": data["battery"],
                "anc": data["anc"],
            })
        else:
            b = data["battery"] or {}
            print(
                f"L {_format_batt_side(b.get('left'), b.get('left_charging', False))} | "
                f"R {_format_batt_side(b.get('right'), b.get('right_charging', False))} | "
                f"Case {_format_batt_side(b.get('case'), b.get('case_charging', False))}"
            )
        return 0

    if cmd == "info":
        tinfo = client.read_target_info() or {}
        fw_raw = client.read_qcy(protocol.QCY_CMD_FIRMWARE)
        name_raw = client.read_qcy(protocol.QCY_CMD_RENAME)
        payload = {
            "connected": True,
            "error": "",
            "mac": client.mac,
            "name": protocol.decode_name(name_raw) if name_raw else dev_name,
            "firmware": protocol.decode_firmware(fw_raw) if fw_raw else "",
            "target_info": tinfo,
        }
        if use_json:
            _print_json(payload)
        else:
            print(f"Name:      {payload['name']}")
            print(f"EDR MAC:   {payload['mac']}")
            if tinfo.get("ble_mac"):
                print(f"BLE MAC:   {tinfo['ble_mac']}")
            print(f"Firmware:  {payload['firmware'] or tinfo.get('fw_bcd', '')}")
            if "qcy_vid" in tinfo and "pid" in tinfo:
                print(f"VID / PID: 0x{tinfo['qcy_vid']:04X} / 0x{tinfo['pid']:04X}")
            if "sdk_type" in tinfo:
                print(f"SDK Type:  0x{tinfo['sdk_type']:02X} ({tinfo.get('pro_code', '')})")
            if "dialect" in tinfo:
                print(f"Dialect:   {tinfo['dialect']}")
        return 0

    if cmd == "anc":
        if args.mode is None:
            anc_raw = client.read_qcy(protocol.QCY_CMD_ANC)
            anc = protocol.decode_anc(anc_raw) if anc_raw else {"mode": "unknown", "scene": None, "strength": None}
            if use_json:
                _print_json({"connected": True, "error": "", "mac": client.mac, "anc": anc})
            else:
                print(anc)
            return 0

        cur_scene = "indoor"
        cur_strength = 2
        if args.mode == "anc" or (args.mode in protocol.ANC_SCENES_WITH_STRENGTH and args.strength is None):
            cur_raw = client.read_qcy(protocol.QCY_CMD_ANC)
            cur = protocol.decode_anc(cur_raw) if cur_raw else {}
            if cur.get("scene") in protocol.ANC_SCENES:
                cur_scene = cur["scene"]
            if isinstance(cur.get("strength"), int) and cur["strength"] in (0, 1, 2):
                cur_strength = cur["strength"]
        payload = protocol.encode_anc(
            args.mode,
            strength=args.strength,
            current_scene=cur_scene,
            current_strength=cur_strength,
        )
        client.write_qcy(protocol.QCY_CMD_ANC, payload, wait_timeout=2.5, wait_notify_timeout=1.2)
        st = client.read_status(fallback_name=dev_name)
        if use_json:
            _print_json(st)
        else:
            _print_status_text(st)
        return 0

    if cmd == "eq":
        eq_cmd = getattr(args, "eq_cmd", None)
        if eq_cmd == "presets":
            if use_json:
                _print_json({"presets": list(protocol.EQ_PRESET_NAMES)})
            else:
                for p in protocol.EQ_PRESETS:
                    print(f"{p.name:12s} (id={p.preset_id:2d}, master={p.master_db:+.1f} dB, {len(p.bands)} bands)")
            return 0
        if eq_cmd == "preset":
            client.write_qcy(protocol.QCY_CMD_EQ_V2, protocol.encode_eq_v2_preset(args.name))
            time.sleep(0.08)
            st = client.read_status(fallback_name=dev_name)
            if use_json:
                _print_json(st)
            else:
                _print_status_text(st)
            return 0
        if eq_cmd == "custom":
            client.write_qcy(protocol.QCY_CMD_EQ_V2, protocol.encode_eq_v2_custom(args.gains))
            time.sleep(0.08)
            st = client.read_status(fallback_name=dev_name)
            if use_json:
                _print_json(st)
            else:
                _print_status_text(st)
            return 0
        eq_raw = client.read_qcy(protocol.QCY_CMD_EQ_V2)
        eq = protocol.decode_eq_v2(eq_raw) if eq_raw else {"id": None, "preset": "unknown", "master_db": 0.0, "bands": []}
        if use_json:
            _print_json({"connected": True, "error": "", "mac": client.mac, "eq": eq})
        else:
            print(f"Preset: {eq['preset']} (id={eq['id']}, master={eq['master_db']:+.2f} dB)")
            for b in eq["bands"]:
                print(f"  {b['freq']:5d} Hz  {b['gain_db']:+6.2f} dB  Q={b['q']:.2f}  type={b['type']}")
        return 0

    if cmd == "ldac":
        return _toggle_exclusive_feature(
            client,
            target_cmd=protocol.QCY_CMD_LDAC,
            other_cmd=protocol.QCY_CMD_MULTIPOINT,
            enabled=bool(args.state),
            prefer_ldac=bool(args.state),
            auto_reconnect=not getattr(args, "no_reconnect", False),
            dev_name=dev_name,
            use_json=use_json,
        )

    if cmd == "multipoint":
        return _toggle_exclusive_feature(
            client,
            target_cmd=protocol.QCY_CMD_MULTIPOINT,
            other_cmd=protocol.QCY_CMD_LDAC,
            enabled=bool(args.state),
            prefer_ldac=False,
            auto_reconnect=not getattr(args, "no_reconnect", False),
            dev_name=dev_name,
            use_json=use_json,
        )

    if cmd == "sleep":
        client.write_qcy(protocol.QCY_CMD_SLEEP_MODE, protocol.encode_two_off(args.state))
        time.sleep(0.08)
        st = client.read_status(fallback_name=dev_name)
        if use_json:
            _print_json(st)
        else:
            _print_status_text(st)
        return 0

    if cmd == "balance":
        client.write_qcy(protocol.QCY_CMD_BALANCE, protocol.encode_balance(args.value))
        time.sleep(0.08)
        st = client.read_status(fallback_name=dev_name)
        if use_json:
            _print_json(st)
        else:
            _print_status_text(st)
        return 0

    if cmd == "tone-volume":
        tone_raw = client.read_qcy(protocol.QCY_CMD_TONE_VOLUME)
        _, max_vol = protocol.decode_tone_volume(tone_raw) if tone_raw else (5, 8)
        client.write_qcy(protocol.QCY_CMD_TONE_VOLUME, protocol.encode_tone_volume(args.value, max_vol))
        time.sleep(0.08)
        st = client.read_status(fallback_name=dev_name)
        if use_json:
            _print_json(st)
        else:
            _print_status_text(st)
        return 0

    if cmd == "auto-off":
        client.write_qcy(protocol.QCY_CMD_AUTO_OFF, protocol.encode_auto_off(args.minutes))
        time.sleep(0.08)
        st = client.read_status(fallback_name=dev_name)
        if use_json:
            _print_json(st)
        else:
            _print_status_text(st)
        return 0

    if cmd == "keys":
        keys_raw = client.read_qcy(protocol.QCY_CMD_KEYS) or b""
        if getattr(args, "keys_cmd", None) == "set":
            updated = protocol.update_keys_payload(keys_raw, args.gesture, args.action)
            client.write_qcy(protocol.QCY_CMD_KEYS, updated)
            time.sleep(0.08)
            keys_raw = client.read_qcy(protocol.QCY_CMD_KEYS) or updated
        decoded = protocol.decode_keys(keys_raw)
        if use_json:
            _print_json({"connected": True, "error": "", "mac": client.mac, "keys": decoded})
        else:
            for g in protocol.KEY_GESTURES:
                print(f"{g:10s}: {decoded.get(g, 'unknown')}")
        return 0

    return 1


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    use_json = bool(getattr(args, "json", False))
    mac_arg = getattr(args, "mac", None)
    explicit_mac = mac_arg or os.environ.get("QCY_MAC")

    # Local offline command: eq presets does not need earbuds connected
    if args.cmd == "eq" and getattr(args, "eq_cmd", None) == "presets":
        if use_json:
            _print_json({"presets": list(protocol.EQ_PRESET_NAMES)})
        else:
            for p in protocol.EQ_PRESETS:
                print(f"{p.name:12s} (id={p.preset_id:2d}, master={p.master_db:+.1f} dB, {len(p.bands)} bands)")
        return 0

    try:
        found = discover_qcy_device(mac_arg)
    except ValueError as exc:
        if use_json:
            _print_json({"connected": False, "error": str(exc)})
        else:
            print(f"Error: {exc}", file=sys.stderr)
        return 1

    if found is None:
        if explicit_mac:
            target_mac = explicit_mac.strip().upper()
            msg = f"Target QCY earbuds {target_mac} are no longer connected"
            if use_json:
                _print_json({"connected": False, "error": msg, "mac": target_mac})
            else:
                print(f"Error: {msg}", file=sys.stderr)
            return 1
        msg = "No connected QCY earbuds found"
        if use_json:
            _print_json({"connected": False, "error": msg})
            return 0
        print(f"Error: {msg}", file=sys.stderr)
        return 1

    mac, dev_name = found
    try:
        with QcyRfcommClient(mac) as client:
            return _handle_command(args, client, dev_name)
    except (OSError, ValueError, RuntimeError) as exc:
        if use_json:
            _print_json({"connected": False, "error": str(exc), "mac": mac})
            return 1 if explicit_mac else 0
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
