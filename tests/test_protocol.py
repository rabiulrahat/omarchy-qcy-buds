"""Unit tests for qcy_ctl.protocol using live-captured N20 Pro frames."""

from __future__ import annotations

import contextlib
import io
import json
import struct
import unittest
from unittest import mock

from qcy_ctl import cli, protocol, transport


class TestProtocolCodecs(unittest.TestCase):
    def test_rcsp_frame_roundtrip_and_resync(self) -> None:
        frame = protocol.encode_qcy_read(5, protocol.QCY_CMD_BATTERY)
        self.assertEqual(frame, bytes.fromhex("fedcbac0ff000405fe012fef"))
        noisy = b"\x00\xfe\xdc" + frame + b"\x99" + protocol.encode_rcsp(0xD5, b"\x06")
        decoded = protocol.decode_rcsp_frames(noisy)
        self.assertEqual(len(decoded), 2)
        self.assertEqual(decoded[0], (0xC0, 0xFF, bytes.fromhex("05fe012f")))
        self.assertEqual(decoded[1], (0xC0, 0xD5, b"\x06"))

    def test_forbidden_commands_raise(self) -> None:
        for cid in (0x01, 0x02, 0x03, 0x18):
            with self.assertRaises(ValueError):
                protocol.encode_qcy_write(1, cid, b"\x00")
        for op in (0xE7, 0xC5):
            with self.assertRaises(ValueError):
                protocol.encode_rcsp(op, b"\x00")

    def test_parse_live_target_info(self) -> None:
        raw = bytes.fromhex(
            "fedcba00030078000202002005016400000109020011223344558e01070400000000000003"
            "05221102060a04080100010409000000050a1c528079110b68453979667365583655644b3772"
            "4668150c6a6c5f73646b5f61633639375f7075626c697368050d0110021c0811000011223344"
            "6602120003130600051500000000ef"
        )
        frames = protocol.decode_rcsp_frames(raw)
        self.assertEqual(len(frames), 1)
        flags, opcode, body = frames[0]
        self.assertEqual((flags, opcode), (0x00, 0x03))
        info = protocol.parse_target_info(body)
        self.assertEqual(info["dialect"], "qcy-jl-new")
        self.assertEqual(info["protocol_version"], "2.0")
        self.assertEqual(info["edr_mac"], "00:11:22:33:44:55")
        self.assertEqual(info["ble_mac"], "00:11:22:33:44:66")
        self.assertEqual(info["qcy_vid"], 0x521C)
        self.assertEqual(info["pid"], 0x8079)
        self.assertEqual(info["sdk_type"], 0x0A)
        self.assertEqual(info["mtu_send"], 272)
        self.assertEqual(info["mtu_recv"], 540)

    def test_parse_live_qcy_responses(self) -> None:
        # 0x2F battery: L=100, R=100, Case=0 (unavailable)
        batt_frame = bytes.fromhex("fedcba00ff000700102f03646400ef")
        _, _, body = protocol.decode_rcsp_frames(batt_frame)[0]
        status, sn, cid, params = protocol.parse_qcy_response(body)
        self.assertEqual((status, sn, cid), (0, 0x10, 0x2F))
        batt = protocol.decode_battery(params)
        self.assertEqual(batt["left"], 100)
        self.assertEqual(batt["right"], 100)
        self.assertIsNone(batt["case"])
        self.assertFalse(batt["left_charging"])

        # Charging flag check
        batt_chg = protocol.decode_battery(bytes([0x80 | 85, 90, 0x80 | 50]))
        self.assertTrue(batt_chg["left_charging"])
        self.assertEqual(batt_chg["left"], 85)
        self.assertFalse(batt_chg["right_charging"])
        self.assertEqual(batt_chg["case"], 50)
        self.assertTrue(batt_chg["case_charging"])

        # 0x30 firmware
        self.assertEqual(protocol.decode_firmware(bytes.fromhex("02020b")), "2.2.11")
        # 0x18 name
        self.assertEqual(
            protocol.decode_name(bytes.fromhex("514359204d656c6f42756473204e32302050726f")),
            "QCY MeloBuds N20 Pro",
        )
        # 0x17 ANC
        anc = protocol.decode_anc(bytes.fromhex("010302"))
        self.assertEqual(anc, {"mode": "anc", "scene": "indoor", "strength": 2, "raw": "010302"})

    def test_anc_encoding(self) -> None:
        self.assertEqual(protocol.encode_anc("off"), bytes.fromhex("020000"))
        self.assertEqual(protocol.encode_anc("transparency"), bytes.fromhex("030104"))
        self.assertEqual(protocol.encode_anc("indoor", "high"), bytes.fromhex("010302"))
        self.assertEqual(protocol.encode_anc("commuting", 1), bytes.fromhex("010201"))
        self.assertEqual(protocol.encode_anc("noisy", "low"), bytes.fromhex("010100"))
        self.assertEqual(protocol.encode_anc("anti_wind", 2), bytes.fromhex("010400"))
        self.assertEqual(protocol.encode_anc("adaptive", 2), bytes.fromhex("010500"))
        self.assertEqual(
            protocol.encode_anc("anc", current_scene="commuting", current_strength=1),
            bytes.fromhex("010201"),
        )

    def test_live_eq_v2_matches_default_preset_byte_for_byte(self) -> None:
        live_params = bytes.fromhex(
            "01aefc18006cfd9600042b00c8004800029600c8fb4f0002c7019600500002"
            "b80bf401640002e015d4fe96000260225802960002bc3490016e0003"
        )
        decoded = protocol.decode_eq_v2(live_params)
        self.assertEqual(decoded["id"], 1)
        self.assertEqual(decoded["preset"], "default")
        self.assertEqual(decoded["master_db"], -8.5)
        self.assertEqual(len(decoded["bands"]), 8)
        self.assertEqual(protocol.encode_eq_v2_preset("default"), live_params)

    def test_custom_eq_v2_clamps_and_computes_master_gain(self) -> None:
        payload = protocol.encode_eq_v2_custom([12.0, 4.0, 0.0, -2.0, -10.0, 0.0, 1.5, 2.0, 3.0, 0.0])
        decoded = protocol.decode_eq_v2(payload)
        self.assertEqual(decoded["id"], 0xFF)
        self.assertEqual(decoded["preset"], "custom")
        self.assertEqual(decoded["master_db"], -8.0)
        self.assertEqual(len(decoded["bands"]), 10)
        self.assertEqual(decoded["bands"][0]["gain_db"], 8.0)
        self.assertEqual(decoded["bands"][4]["gain_db"], -8.0)

    def test_zero_off_vs_two_off_and_auto_off(self) -> None:
        self.assertEqual(protocol.encode_zero_off(True), b"\x01")
        self.assertEqual(protocol.encode_zero_off(False), b"\x00")
        self.assertFalse(protocol.decode_zero_off(b"\x00"))
        self.assertEqual(protocol.encode_two_off(True), b"\x01")
        self.assertEqual(protocol.encode_two_off(False), b"\x02")
        self.assertFalse(protocol.decode_two_off(b"\x02"))
        self.assertEqual(protocol.decode_auto_off(bytes.fromhex("ffff0000")), 0)
        self.assertEqual(protocol.encode_auto_off(0), bytes.fromhex("ffff0000"))
        self.assertEqual(protocol.encode_auto_off(30), struct.pack("<HH", 30, 0))
        self.assertEqual(protocol.decode_auto_off(protocol.encode_auto_off(30)), 30)

    def test_keys_preserve_tail_bytes(self) -> None:
        live_keys = bytes.fromhex("0100020003010401050206030700080009040a0b4180428043804480458046804780488049804a80")
        decoded = protocol.decode_keys(live_keys)
        self.assertEqual(decoded["l-single"], "none")
        self.assertEqual(decoded["r-double"], "play_pause")
        self.assertEqual(decoded["l-triple"], "previous")
        self.assertEqual(decoded["r-triple"], "next")
        self.assertEqual(decoded["l-hold"], "voice_assistant")
        self.assertEqual(decoded["r-hold"], "noise_control")

        updated = protocol.update_keys_payload(live_keys, "l-hold", "noise_control")
        self.assertEqual(len(updated), len(live_keys))
        self.assertEqual(updated[-20:], live_keys[-20:])
        self.assertEqual(protocol.decode_keys(updated)["l-hold"], "noise_control")

    def test_cli_common_flags_before_or_after_subcommand(self) -> None:
        parser = cli._build_parser()
        a1 = parser.parse_args(["--json", "--mac", "00:11:22:33:44:55", "anc", "indoor", "--strength", "1"])
        self.assertTrue(a1.json)
        self.assertEqual(a1.mac, "00:11:22:33:44:55")
        a2 = parser.parse_args(["anc", "indoor", "--strength", "1", "--json", "--mac", "00:11:22:33:44:55"])
        self.assertTrue(a2.json)
        self.assertEqual(a2.mac, "00:11:22:33:44:55")

    def test_openrcsp_sdk_backing(self) -> None:
        from openrcsp_sdk import dialect as sdk_dialect
        from openrcsp_sdk import qcy_jl_new as sdk_qcy

        self.assertEqual(
            [p.name for p in protocol.EQ_PRESETS],
            list(sdk_qcy.QCY_N20_PRO_PRESETS.keys()),
        )
        for p in protocol.EQ_PRESETS:
            self.assertEqual(p.bands, sdk_qcy.QCY_N20_PRO_PRESETS[p.name].bands)
        selected = sdk_dialect.select_dialect({10: bytes.fromhex("1c528079")})
        self.assertEqual(selected.name, "qcy-jl-new")


class TestReconnectLogic(unittest.TestCase):
    def test_reconnect_bt_device_reclaims_after_drop(self) -> None:
        calls: list[list[str]] = []

        def fake_btctl(args: list[str], timeout: float = 3.0) -> str:
            calls.append(args)
            if args[:1] == ["info"]:
                info_count = sum(1 for c in calls if c[:1] == ["info"])
                if info_count == 1:
                    return "Connected: yes\n"
                if info_count == 2:
                    return "Connected: no\n"
                return "Connected: yes\n"
            return ""

        clock = {"t": 0.0}

        def fake_mono() -> float:
            clock["t"] += 0.3
            return clock["t"]

        with (
            mock.patch.object(transport, "_run_bluetoothctl", side_effect=fake_btctl),
            mock.patch.object(transport.time, "monotonic", side_effect=fake_mono),
            mock.patch.object(transport.time, "sleep"),
        ):
            ok = transport.reconnect_bt_device("00:11:22:33:44:55", drop_wait=2.5, timeout=15.0)

        self.assertTrue(ok)
        self.assertIn(["connect", "00:11:22:33:44:55"], calls)

    def test_reconnect_bt_device_no_drop_returns_true(self) -> None:
        calls: list[list[str]] = []

        def fake_btctl(args: list[str], timeout: float = 3.0) -> str:
            calls.append(args)
            return "Connected: yes\n"

        clock = {"t": 0.0}

        def fake_mono() -> float:
            clock["t"] += 0.5
            return clock["t"]

        with (
            mock.patch.object(transport, "_run_bluetoothctl", side_effect=fake_btctl),
            mock.patch.object(transport.time, "monotonic", side_effect=fake_mono),
            mock.patch.object(transport.time, "sleep"),
        ):
            ok = transport.reconnect_bt_device("00:11:22:33:44:55", drop_wait=2.5, timeout=15.0)

        self.assertTrue(ok)
        self.assertFalse(any(c[:1] == ["connect"] for c in calls))

    def test_reconnect_bt_device_timeout_returns_false(self) -> None:
        clock = {"t": 0.0}

        def fake_mono() -> float:
            clock["t"] += 5.0
            return clock["t"]

        with (
            mock.patch.object(transport, "_run_bluetoothctl", return_value="Connected: no\n"),
            mock.patch.object(transport.time, "monotonic", side_effect=fake_mono),
            mock.patch.object(transport.time, "sleep"),
        ):
            ok = transport.reconnect_bt_device("00:11:22:33:44:55", drop_wait=2.5, timeout=15.0)

        self.assertFalse(ok)

    def test_find_ldac_card_profile(self) -> None:
        cards_with_ldac = """
Card #42
\tName: bluez_card.00_11_22_33_44_55
\tDriver: module-bluez5-device.c
\tProfiles:
\t\toff: Off (sinks: 0, sources: 0, priority: 0, available: yes)
\t\ta2dp-sink-aac: High Fidelity Playback (A2DP Sink, codec AAC) (sinks: 1, sources: 0, priority: 133, available: yes)
\t\ta2dp-sink-ldac: High Fidelity Playback (A2DP Sink, codec LDAC) (sinks: 1, sources: 0, priority: 135, available: yes)
\tActive Profile: a2dp-sink-aac
"""
        self.assertEqual(
            transport.find_ldac_card_profile(cards_with_ldac, "00:11:22:33:44:55"),
            ("bluez_card.00_11_22_33_44_55", "a2dp-sink-ldac"),
        )

        already_active = cards_with_ldac.replace(
            "Active Profile: a2dp-sink-aac", "Active Profile: a2dp-sink-ldac"
        )
        self.assertIsNone(
            transport.find_ldac_card_profile(already_active, "00:11:22:33:44:55")
        )

        no_ldac = cards_with_ldac.replace(
            "\t\ta2dp-sink-ldac: High Fidelity Playback (A2DP Sink, codec LDAC) (sinks: 1, sources: 0, priority: 135, available: yes)\n",
            "",
        )
        self.assertIsNone(
            transport.find_ldac_card_profile(no_ldac, "00:11:22:33:44:55")
        )

    def test_cli_no_reconnect_flag(self) -> None:
        parser = cli._build_parser()
        ldac_default = parser.parse_args(["ldac", "on"])
        self.assertFalse(ldac_default.no_reconnect)
        ldac_skip = parser.parse_args(["ldac", "on", "--no-reconnect"])
        self.assertTrue(ldac_skip.no_reconnect)
        mp_skip = parser.parse_args(["multipoint", "on", "--no-reconnect"])
        self.assertTrue(mp_skip.no_reconnect)

    def test_discover_pinned_mac_does_not_fallback_to_other_device(self) -> None:
        def fake_btctl(args: list[str], timeout: float = 3.0) -> str:
            if args == ["info", "00:11:22:33:44:55"]:
                return "Name: QCY MeloBuds N20 Pro\nModalias: bluetooth:v05D6p000Ad0240\nConnected: no\n"
            if args == ["devices", "Connected"]:
                return "Device 00:11:22:33:44:66 QCY MeloBuds N20 Pro\n"
            if args == ["info", "00:11:22:33:44:66"]:
                return "Name: QCY MeloBuds N20 Pro\nModalias: bluetooth:v05D6p000Ad0240\nConnected: yes\n"
            return ""

        with mock.patch.object(transport, "_run_bluetoothctl", side_effect=fake_btctl):
            self.assertIsNone(transport.discover_qcy_device("00:11:22:33:44:55"))
            self.assertEqual(
                transport.discover_qcy_device(None),
                ("00:11:22:33:44:66", "QCY MeloBuds N20 Pro"),
            )

    def test_cli_targeted_write_fails_when_device_disconnected(self) -> None:
        buf = io.StringIO()
        with (
            mock.patch.object(cli, "discover_qcy_device", return_value=None),
            contextlib.redirect_stdout(buf),
        ):
            rc = cli.main(["--json", "--mac", "00:11:22:33:44:55", "anc", "off"])
        self.assertEqual(rc, 1)
        out = json.loads(buf.getvalue())
        self.assertFalse(out["connected"])
        self.assertEqual(out["mac"], "00:11:22:33:44:55")
        self.assertIn("no longer connected", out["error"])


if __name__ == "__main__":
    unittest.main()
