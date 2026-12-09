"""JieLi RCSP + QCY JL_NEW (0xFF) wire codecs backed by OpenRCSP-SDK."""

from __future__ import annotations

import struct
from dataclasses import dataclass
from typing import Any

from openrcsp_sdk import dialect as D
from openrcsp_sdk import protocol as P
from openrcsp_sdk import qcy_jl_new as Q

RCSP_MAGIC = P.MAGIC
RCSP_END = P.END_FLAG

OPCODE_TARGET_INFO = P.CMD_GET_TARGET_INFO
OPCODE_GET_ADV_INFO = P.CMD_GET_ADV_INFO
OPCODE_LOW_LATENCY = P.CMD_GET_LOW_LATENCY_SETTINGS
OPCODE_DEV_CONFIGURE = P.CMD_GET_DEV_CONFIGURE
OPCODE_CUSTOM = P.CMD_CUSTOM

QCY_CMD_RESET_DEFAULT = Q.QCY_CMD_RESET_DEFAULT
QCY_CMD_CLEAR_PAIRING = Q.QCY_CMD_CLEAR_PAIRING
QCY_CMD_FACTORY_RESET = Q.QCY_CMD_FACTORY_RESET
QCY_CMD_GAME_MODE = Q.QCY_CMD_GAME_MODE
QCY_CMD_SLEEP_MODE = Q.QCY_CMD_SLEEP_MODE
QCY_CMD_AUTO_OFF = Q.QCY_CMD_AUTO_OFF
QCY_CMD_BALANCE = Q.QCY_CMD_BALANCE
QCY_CMD_ANC = Q.QCY_CMD_ANC
QCY_CMD_RENAME = Q.QCY_CMD_RENAME
QCY_CMD_LANGUAGE = Q.QCY_CMD_LANGUAGE
QCY_CMD_TONE_VOLUME = Q.QCY_CMD_TONE_VOLUME
QCY_CMD_STANDBY = Q.QCY_CMD_STANDBY
QCY_CMD_EQ_V2 = Q.QCY_CMD_EQ_V2
QCY_CMD_LDAC = Q.QCY_CMD_LDAC
QCY_CMD_MULTIPOINT = Q.QCY_CMD_MULTIPOINT
QCY_CMD_KEYS = Q.QCY_CMD_KEYS
QCY_CMD_BATTERY = Q.QCY_CMD_BATTERY
QCY_CMD_FIRMWARE = Q.QCY_CMD_FIRMWARE
QCY_CMD_ENV_ADAPT = Q.QCY_CMD_ENV_ADAPT
QCY_CMD_GAME_CONFIG = Q.QCY_CMD_GAME_CONFIG
QCY_CMD_READ_REQ = Q.QCY_CMD_READ_REQ

FORBIDDEN_QCY_CMDS = Q.FORBIDDEN_WRITE_CMDS
FORBIDDEN_RCSP_OPCODES = frozenset({P.CMD_REBOOT_DEVICE, 0xC5})

ANC_MODE_ANC = Q.ANC_MODE_ANC
ANC_MODE_OFF = Q.ANC_MODE_OFF
ANC_MODE_TRANSPARENCY = Q.ANC_MODE_TRANSPARENCY

ANC_SCENES = Q.ANC_SCENES
ANC_SCENE_BY_ID = Q.ANC_SCENE_NAMES
ANC_SCENES_WITH_STRENGTH = Q.ANC_SCENES_WITH_STRENGTH

ANC_STRENGTHS: dict[str, int] = {
    "low": 0,
    "0": 0,
    "medium": 1,
    "mid": 1,
    "1": 1,
    "high": 2,
    "2": 2,
}

CUSTOM_EQ_ID = Q.EQ_CUSTOM_ID
CUSTOM_EQ_FREQS = Q.EQ_CUSTOM_FREQS
CUSTOM_EQ_Q = 0.7
CUSTOM_EQ_BAND_TYPE = 2
CUSTOM_EQ_MIN_DB = -8.0
CUSTOM_EQ_MAX_DB = 8.0

EqBand = Q.QcyEqBand


@dataclass(frozen=True)
class EqPreset:
    preset_id: int
    name: str
    master_db: float
    bands: tuple[Q.QcyEqBand, ...]


EQ_PRESETS: tuple[EqPreset, ...] = tuple(
    EqPreset(preset_id=eq_v2.eq_id, name=name, master_db=eq_v2.master_db, bands=eq_v2.bands)
    for name, eq_v2 in Q.QCY_N20_PRO_PRESETS.items()
)

EQ_PRESET_BY_NAME: dict[str, EqPreset] = {p.name: p for p in EQ_PRESETS}
EQ_PRESET_NAME_BY_ID: dict[int, str] = {p.preset_id: p.name for p in EQ_PRESETS}
EQ_PRESET_NAME_BY_ID[CUSTOM_EQ_ID] = "custom"
EQ_PRESET_NAMES: tuple[str, ...] = tuple(p.name for p in EQ_PRESETS)

KEY_GESTURES: dict[str, int] = {
    "l-single": 0x01,
    "r-single": 0x02,
    "l-double": 0x03,
    "r-double": 0x04,
    "l-triple": 0x05,
    "r-triple": 0x06,
    "l-quad": 0x07,
    "r-quad": 0x08,
    "l-hold": 0x09,
    "r-hold": 0x0A,
}
KEY_GESTURE_BY_ID: dict[int, str] = {v: k for k, v in KEY_GESTURES.items()}

KEY_ACTIONS: dict[str, int] = {
    "none": 0x00,
    "play_pause": 0x01,
    "previous": 0x02,
    "next": 0x03,
    "voice_assistant": 0x04,
    "volume_up": 0x05,
    "volume_down": 0x06,
    "game_mode": 0x07,
    "noise_control": 0x0B,
}
KEY_ACTION_BY_ID: dict[int, str] = {v: k for k, v in KEY_ACTIONS.items()}

decode_firmware = Q.decode_firmware
encode_zero_off = Q.encode_zero_off
decode_zero_off = Q.decode_zero_off
encode_two_off = Q.encode_two_off
decode_two_off = Q.decode_two_off
encode_balance = Q.encode_balance
decode_balance = Q.decode_balance
decode_tone_volume = Q.decode_tone_volume
encode_tone_volume = Q.encode_tone_volume
encode_auto_off = Q.encode_auto_off
decode_auto_off = Q.decode_auto_off


def _format_mac(raw: bytes) -> str:
    return ":".join(f"{b:02X}" for b in raw)


def encode_rcsp(opcode: int, body: bytes, flags: int = 0xC0) -> bytes:
    """Wrap a JieLi RCSP payload in FE DC BA ... EF framing via openrcsp_sdk."""
    if opcode in FORBIDDEN_RCSP_OPCODES:
        raise ValueError(f"Refusing forbidden RCSP opcode 0x{opcode:02X}")
    if not (0 <= opcode <= 0xFF and 0 <= flags <= 0xFF):
        raise ValueError("RCSP opcode and flags must fit in one byte")
    if flags & P.FLAG_TYPE_COMMAND:
        if not body:
            return P.MAGIC + bytes([flags, opcode, 0, 0, P.END_FLAG])
        return P.encode_command(
            opcode,
            body[1:],
            sn=body[0],
            has_response=bool(flags & P.FLAG_HAS_RESPONSE),
        )
    if len(body) < 2:
        raise ValueError("RCSP response body must include status and sn")
    return P.encode_response(opcode, sn=body[1], payload=body[2:], status=body[0])


def decode_rcsp_frames(data: bytes) -> list[tuple[int, int, bytes]]:
    """Extract all complete RCSP frames (flags, opcode, body) using FrameDecoder."""
    frames: list[tuple[int, int, bytes]] = []
    for frame in P.FrameDecoder().feed(data):
        flags = (P.FLAG_TYPE_COMMAND if frame.is_command else 0) | (
            P.FLAG_HAS_RESPONSE if frame.has_response else 0
        )
        prefix = (
            bytes([frame.sn & 0xFF])
            if frame.is_command
            else bytes([frame.status & 0xFF, frame.sn & 0xFF])
        )
        if frame.opcode == P.CMD_DATA and frame.xm_opcode is not None:
            prefix += bytes([frame.xm_opcode & 0xFF])
        frames.append((flags, frame.opcode, prefix + frame.payload))
    return frames


def encode_qcy_read(sn: int, cmd_id: int) -> bytes:
    """Build an RCSP 0xFF read request (0xFE 0x01 <cmd_id>) via openrcsp_sdk."""
    return Q.encode_read_frame(cmd_id, sn=sn)


def encode_qcy_write(sn: int, cmd_id: int, params: bytes) -> bytes:
    """Build an RCSP 0xFF write request via openrcsp_sdk, blocking forbidden opcodes."""
    return Q.encode_write_frame(cmd_id, params, sn=sn)


def parse_qcy_response(rcsp_body: bytes) -> tuple[int, int, int, bytes]:
    """Parse an RCSP 0xFF response body into (status, sn, cmd_id, params)."""
    if len(rcsp_body) < 4:
        raise ValueError(f"QCY RCSP response too short ({len(rcsp_body)} bytes)")
    status, sn = rcsp_body[0], rcsp_body[1]
    cmd_id, params = Q.decode_item(rcsp_body[2:])
    return status, sn, cmd_id, params


def decode_target_info_ltvs(ltvs: dict[int, bytes]) -> dict[str, Any]:
    """Decode TargetInfo LTV map and auto-select the active openrcsp_sdk dialect."""
    info: dict[str, Any] = {"dialect": D.select_dialect(ltvs).name}

    if P.LTV_PROTOCOL_VERSION in ltvs and ltvs[P.LTV_PROTOCOL_VERSION]:
        pv = ltvs[P.LTV_PROTOCOL_VERSION][0]
        info["protocol_version"] = f"{pv >> 4}.{pv & 0x0F}"
    if P.LTV_SYSTEM_INFO in ltvs and ltvs[P.LTV_SYSTEM_INFO]:
        info["battery_pct"] = ltvs[P.LTV_SYSTEM_INFO][0]
    if P.LTV_EDR_ADDR in ltvs and len(ltvs[P.LTV_EDR_ADDR]) >= 6:
        info["edr_mac"] = _format_mac(ltvs[P.LTV_EDR_ADDR][:6])
    if P.LTV_FIRMWARE_INFO in ltvs and len(ltvs[P.LTV_FIRMWARE_INFO]) >= 2:
        b0, b1 = ltvs[P.LTV_FIRMWARE_INFO][0], ltvs[P.LTV_FIRMWARE_INFO][1]
        info["fw_bcd"] = f"{b0 >> 4}.{b0 & 0x0F}.{b1 >> 4}.{b1 & 0x0F}"
    if P.LTV_SDK_TYPE in ltvs and ltvs[P.LTV_SDK_TYPE]:
        info["sdk_type"] = ltvs[P.LTV_SDK_TYPE][0]
    if P.LTV_VID_AND_PID in ltvs and len(ltvs[P.LTV_VID_AND_PID]) >= 4:
        vid, pid = Q.parse_vid_pid(ltvs[P.LTV_VID_AND_PID])
        info["qcy_vid"] = vid
        info["pid"] = pid
    if P.LTV_AUTH_KEY in ltvs:
        info["auth_key"] = ltvs[P.LTV_AUTH_KEY].decode("ascii", errors="replace")
    if P.LTV_PROJECT_CODE in ltvs:
        info["pro_code"] = ltvs[P.LTV_PROJECT_CODE].decode("ascii", errors="replace")
    if P.LTV_PROTOCOL_MTU in ltvs and len(ltvs[P.LTV_PROTOCOL_MTU]) >= 4:
        info["mtu_send"], info["mtu_recv"] = struct.unpack(">HH", ltvs[P.LTV_PROTOCOL_MTU][:4])
    if P.LTV_BLE_INFO in ltvs and len(ltvs[P.LTV_BLE_INFO]) >= 7:
        info["ble_mac"] = _format_mac(ltvs[P.LTV_BLE_INFO][1:7])
    if P.LTV_DEV_SUPPORT_FUNC in ltvs and len(ltvs[P.LTV_DEV_SUPPORT_FUNC]) >= 2:
        info["custom_version"] = struct.unpack(">H", ltvs[P.LTV_DEV_SUPPORT_FUNC][:2])[0]
    return info


def parse_target_info(body: bytes) -> dict[str, Any]:
    """Decode an RCSP 0x03 GetTargetInfo response body."""
    if len(body) < 2:
        raise ValueError("GetTargetInfo response too short")
    status, sn = body[0], body[1]
    ltvs = {a.type: a.data for a in P.parse_ltv(body[2:])}
    info = decode_target_info_ltvs(ltvs)
    info["status"] = status
    info["sn"] = sn
    return info


def parse_adv_info(body: bytes) -> dict[str, Any]:
    """Decode an RCSP 0xC1 GetADVInfo response body."""
    if len(body) < 2:
        raise ValueError("GetADVInfo response too short")
    ltvs = {a.type: a.data for a in P.parse_ltv(body[2:])}
    out: dict[str, Any] = {"status": body[0], "sn": body[1]}
    if 0x00 in ltvs and len(ltvs[0x00]) >= 3:
        out["battery"] = decode_battery(ltvs[0x00][:3])
    if 0x06 in ltvs and len(ltvs[0x06]) >= 6:
        out["sig_vid"] = struct.unpack(">H", ltvs[0x06][0:2])[0]
        out["qcy_vid"] = struct.unpack("<H", ltvs[0x06][2:4])[0]
        out["pid"] = struct.unpack(">H", ltvs[0x06][4:6])[0]
    return out


def decode_battery(params: bytes) -> dict[str, Any]:
    """Decode QCY 0x2F [left, right, case] bytes via openrcsp_sdk."""
    changes = Q.decode_battery(params)

    def _opt(pct: int, raw: int) -> int | None:
        return None if pct == 0 or (raw & 0x7F) > 100 else pct

    return {
        "left": _opt(int(changes["LeftBattery"]), params[0]),
        "right": _opt(int(changes["RightBattery"]), params[1]),
        "case": _opt(int(changes["CaseBattery"]), params[2]),
        "left_charging": bool(changes["LeftCharging"]),
        "right_charging": bool(changes["RightCharging"]),
        "case_charging": bool(changes["CaseCharging"]),
    }


def decode_name(params: bytes) -> str:
    """Decode QCY 0x18 UTF-8 device name."""
    return params.rstrip(b"\x00").decode("utf-8", errors="replace").strip()


def encode_anc(
    mode_or_scene: str,
    strength: str | int | None = None,
    current_scene: str = "indoor",
    current_strength: int = 2,
) -> bytes:
    """Encode a 3-byte QCY 0x17 ANC Setting payload via openrcsp_sdk."""
    key = mode_or_scene.strip().lower().replace("-", "_")
    if key in ("off", "transparency"):
        return Q.QcyAncSetting.from_name(key).encode()

    if key == "anc":
        scene_name = current_scene if current_scene in ANC_SCENES else "indoor"
    elif key in ANC_SCENES:
        scene_name = key
    else:
        raise ValueError(f"Unknown ANC mode or scene: {mode_or_scene!r}")

    if scene_name in ANC_SCENES_WITH_STRENGTH:
        if strength is None:
            level = max(0, min(2, int(current_strength)))
        else:
            skey = str(strength).strip().lower()
            if skey not in ANC_STRENGTHS:
                raise ValueError(f"Invalid ANC strength {strength!r}; expected low|medium|high|0|1|2")
            level = ANC_STRENGTHS[skey]
    else:
        level = 0
    return Q.QcyAncSetting.from_name(scene_name, strength=level).encode()


def decode_anc(params: bytes) -> dict[str, Any]:
    """Decode a 3-byte QCY 0x17 ANC Setting payload via openrcsp_sdk."""
    anc = Q.QcyAncSetting.decode(params)
    if anc.mode == ANC_MODE_ANC:
        mode = "anc"
        scene: str | None = anc.scene_name
        strength: int | None = anc.strength
    elif anc.mode == ANC_MODE_OFF:
        mode = "off"
        scene = None
        strength = None
    elif anc.mode == ANC_MODE_TRANSPARENCY:
        mode = "transparency"
        scene = None
        strength = anc.strength
    else:
        mode = anc.mode_name
        scene = str(anc.scene)
        strength = anc.strength
    return {
        "mode": mode,
        "scene": scene,
        "strength": strength,
        "raw": params[:3].hex(),
    }


def decode_eq_v2(params: bytes) -> dict[str, Any]:
    """Decode QCY 0x22 parametric EQ v2 response via openrcsp_sdk."""
    eq_v2 = Q.QcyEqV2.decode(params)
    return {
        "id": eq_v2.eq_id,
        "preset": EQ_PRESET_NAME_BY_ID.get(eq_v2.eq_id, f"preset_{eq_v2.eq_id}"),
        "master_db": eq_v2.master_db,
        "bands": [
            {"freq": b.freq, "gain_db": b.gain_db, "q": b.q, "type": b.band_type}
            for b in eq_v2.bands
        ],
    }


def encode_eq_v2_preset(name: str) -> bytes:
    """Encode a known N20 Pro factory EQ preset for QCY 0x22 via openrcsp_sdk."""
    key = name.strip().lower().replace("-", "_").replace(" ", "_")
    if key not in Q.QCY_N20_PRO_PRESETS:
        raise ValueError(f"Unknown EQ preset {name!r}; expected one of: {', '.join(EQ_PRESET_NAMES)}")
    return Q.QCY_N20_PRO_PRESETS[key].encode()


def encode_eq_v2_custom(gains_db: list[float] | tuple[float, ...]) -> bytes:
    """Encode a 10-band custom peaking EQ curve (id=0xFF) via openrcsp_sdk."""
    return Q.QcyEqV2.custom(gains_db).encode()


def decode_keys(params: bytes) -> dict[str, str]:
    """Decode QCY 0x2B pairs into {gesture_name: action_name} (ignoring 0x41+ slots)."""
    result: dict[str, str] = {}
    for i in range(0, len(params) - 1, 2):
        kid, aid = params[i], params[i + 1]
        if kid in KEY_GESTURE_BY_ID:
            result[KEY_GESTURE_BY_ID[kid]] = KEY_ACTION_BY_ID.get(aid, f"0x{aid:02X}")
    return result


def update_keys_payload(current_params: bytes, gesture: str, action: str) -> bytes:
    """Update a single gesture's action in 0x2B while preserving all other pairs."""
    gkey = gesture.strip().lower()
    akey = action.strip().lower()
    if gkey not in KEY_GESTURES:
        raise ValueError(f"Unknown gesture {gesture!r}; expected one of: {', '.join(KEY_GESTURES)}")
    if akey not in KEY_ACTIONS:
        raise ValueError(f"Unknown action {action!r}; expected one of: {', '.join(KEY_ACTIONS)}")
    target_kid = KEY_GESTURES[gkey]
    target_aid = KEY_ACTIONS[akey]

    buf = bytearray(current_params)
    updated = False
    for i in range(0, len(buf) - 1, 2):
        if buf[i] == target_kid:
            buf[i + 1] = target_aid
            updated = True
            break
    if not updated:
        buf.extend([target_kid, target_aid])
    return bytes(buf)
