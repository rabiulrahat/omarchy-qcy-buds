"""Pure, stateless JieLi RCSP + QCY JL_NEW (0xFF) wire codecs for N20 Pro (0x8079)."""

from __future__ import annotations

import struct
from dataclasses import dataclass
from typing import Any

RCSP_MAGIC = b"\xfe\xdc\xba"
RCSP_END = 0xEF

OPCODE_TARGET_INFO = 0x03
OPCODE_GET_ADV_INFO = 0xC1
OPCODE_LOW_LATENCY = 0xD5
OPCODE_DEV_CONFIGURE = 0xD9
OPCODE_CUSTOM = 0xFF

QCY_CMD_RESET_DEFAULT = 0x01
QCY_CMD_CLEAR_PAIRING = 0x02
QCY_CMD_FACTORY_RESET = 0x03
QCY_CMD_GAME_MODE = 0x09
QCY_CMD_SLEEP_MODE = 0x10
QCY_CMD_AUTO_OFF = 0x14
QCY_CMD_BALANCE = 0x16
QCY_CMD_ANC = 0x17
QCY_CMD_RENAME = 0x18
QCY_CMD_LANGUAGE = 0x19
QCY_CMD_TONE_VOLUME = 0x1D
QCY_CMD_STANDBY = 0x1F
QCY_CMD_EQ_V2 = 0x22
QCY_CMD_LDAC = 0x23
QCY_CMD_MULTIPOINT = 0x24
QCY_CMD_KEYS = 0x2B
QCY_CMD_BATTERY = 0x2F
QCY_CMD_FIRMWARE = 0x30
QCY_CMD_ENV_ADAPT = 0x32
QCY_CMD_GAME_CONFIG = 0x4A
QCY_CMD_READ_REQ = 0xFE

FORBIDDEN_QCY_CMDS = frozenset({
    QCY_CMD_RESET_DEFAULT,
    QCY_CMD_CLEAR_PAIRING,
    QCY_CMD_FACTORY_RESET,
    QCY_CMD_RENAME,
})

FORBIDDEN_RCSP_OPCODES = frozenset({0xE7, 0xC5})

ANC_MODE_ANC = 0x01
ANC_MODE_OFF = 0x02
ANC_MODE_TRANSPARENCY = 0x03

ANC_SCENES: dict[str, int] = {
    "noisy": 0x01,
    "commuting": 0x02,
    "indoor": 0x03,
    "anti_wind": 0x04,
    "adaptive": 0x05,
}
ANC_SCENE_BY_ID: dict[int, str] = {v: k for k, v in ANC_SCENES.items()}
ANC_SCENES_WITH_STRENGTH = frozenset({"noisy", "commuting", "indoor"})

ANC_STRENGTHS: dict[str, int] = {
    "low": 0,
    "0": 0,
    "medium": 1,
    "mid": 1,
    "1": 1,
    "high": 2,
    "2": 2,
}

CUSTOM_EQ_ID = 0xFF
CUSTOM_EQ_FREQS = (31, 62, 125, 250, 500, 1000, 2000, 4000, 8000, 16000)
CUSTOM_EQ_Q = 0.7
CUSTOM_EQ_BAND_TYPE = 2
CUSTOM_EQ_MIN_DB = -8.0
CUSTOM_EQ_MAX_DB = 8.0


@dataclass(frozen=True)
class EqBand:
    freq: int
    gain_db: float
    q: float
    band_type: int = CUSTOM_EQ_BAND_TYPE


@dataclass(frozen=True)
class EqPreset:
    preset_id: int
    name: str
    master_db: float
    bands: tuple[EqBand, ...]


EQ_PRESETS: tuple[EqPreset, ...] = (
    EqPreset(
        1,
        "default",
        -8.5,
        (
            EqBand(24, -6.6, 1.5, 4),
            EqBand(43, 2.0, 0.72, 2),
            EqBand(150, -10.8, 0.79, 2),
            EqBand(455, 1.5, 0.8, 2),
            EqBand(3000, 5.0, 1.0, 2),
            EqBand(5600, -3.0, 1.5, 2),
            EqBand(8800, 6.0, 1.5, 2),
            EqBand(13500, 4.0, 1.1, 3),
        ),
    ),
    EqPreset(
        2,
        "pop",
        -8.5,
        (
            EqBand(24, -9.5, 1.2, 4),
            EqBand(43, -1.5, 0.6, 2),
            EqBand(150, -10.8, 0.79, 2),
            EqBand(385, 1.0, 0.8, 2),
            EqBand(3000, 4.0, 1.0, 2),
            EqBand(5600, -5.0, 1.5, 2),
            EqBand(8800, 6.0, 1.5, 2),
            EqBand(13500, 5.0, 1.5, 3),
            EqBand(1700, -1.6, 1.1, 2),
        ),
    ),
    EqPreset(
        3,
        "heavy_bass",
        -8.5,
        (
            EqBand(24, -2.5, 1.5, 4),
            EqBand(43, 9.0, 0.5, 2),
            EqBand(150, -11.5, 0.77, 2),
            EqBand(455, 1.5, 0.8, 2),
            EqBand(3000, 5.0, 1.0, 2),
            EqBand(5600, -3.0, 1.5, 2),
            EqBand(8800, 6.0, 1.5, 2),
            EqBand(13500, 4.0, 1.1, 3),
        ),
    ),
    EqPreset(
        4,
        "rock",
        -8.5,
        (
            EqBand(24, -3.6, 1.5, 4),
            EqBand(43, 5.0, 0.5, 2),
            EqBand(150, -10.8, 0.79, 2),
            EqBand(455, 1.5, 0.8, 2),
            EqBand(3000, 2.0, 1.0, 2),
            EqBand(5600, -3.0, 1.5, 2),
            EqBand(8800, 5.0, 1.5, 2),
            EqBand(1450, 4.0, 1.0, 3),
            EqBand(1600, -2.0, 1.3, 2),
        ),
    ),
    EqPreset(
        5,
        "soft",
        -7.0,
        (
            EqBand(24, -10.5, 1.3, 4),
            EqBand(43, -3.0, 0.6, 2),
            EqBand(150, -9.5, 0.72, 2),
            EqBand(350, -6.0, 0.6, 2),
            EqBand(3000, 2.0, 1.0, 2),
            EqBand(5600, -6.0, 1.5, 2),
            EqBand(8700, 5.5, 2.0, 2),
            EqBand(1600, -1.5, 1.5, 2),
        ),
    ),
    EqPreset(
        6,
        "classic",
        -8.5,
        (
            EqBand(24, -4.8, 1.5, 4),
            EqBand(43, 4.0, 0.5, 2),
            EqBand(150, -10.8, 0.79, 2),
            EqBand(335, -1.0, 0.8, 2),
            EqBand(3000, 4.5, 1.3, 2),
            EqBand(5600, 2.0, 1.5, 2),
            EqBand(8800, 8.0, 1.5, 2),
            EqBand(10600, -6.0, 1.0, 2),
        ),
    ),
    EqPreset(
        10,
        "spatial",
        -8.5,
        (
            EqBand(24, -6.6, 1.5, 4),
            EqBand(43, 2.0, 0.72, 2),
            EqBand(150, -10.8, 0.79, 2),
            EqBand(455, 1.5, 0.8, 2),
            EqBand(3000, 5.0, 1.0, 2),
            EqBand(5600, -3.0, 1.5, 2),
            EqBand(8800, 6.0, 1.5, 2),
            EqBand(13500, 4.0, 1.1, 3),
        ),
    ),
    EqPreset(
        13,
        "game",
        -8.5,
        (
            EqBand(22, -6.8, 1.5, 4),
            EqBand(43, 3.5, 0.52, 2),
            EqBand(150, -10.7, 0.79, 2),
            EqBand(265, -1.0, 0.8, 2),
            EqBand(3000, 4.0, 1.0, 2),
            EqBand(5600, -2.0, 1.7, 2),
            EqBand(8800, 8.0, 1.0, 2),
            EqBand(13500, 5.0, 1.1, 3),
            EqBand(1750, -0.8, 1.3, 2),
        ),
    ),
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


def _format_mac(raw: bytes) -> str:
    return ":".join(f"{b:02X}" for b in raw)


def _decode_battery_byte(b: int) -> tuple[int | None, bool]:
    charging = bool(b & 0x80)
    pct = b & 0x7F
    if pct == 0 or pct > 100:
        return None, charging
    return pct, charging


def encode_rcsp(opcode: int, body: bytes, flags: int = 0xC0) -> bytes:
    """Wrap a JieLi RCSP payload in FE DC BA ... EF framing."""
    if opcode in FORBIDDEN_RCSP_OPCODES:
        raise ValueError(f"Refusing forbidden RCSP opcode 0x{opcode:02X}")
    if not (0 <= opcode <= 0xFF and 0 <= flags <= 0xFF):
        raise ValueError("RCSP opcode and flags must fit in one byte")
    return RCSP_MAGIC + bytes([flags, opcode]) + struct.pack(">H", len(body)) + body + bytes([RCSP_END])


def decode_rcsp_frames(data: bytes) -> list[tuple[int, int, bytes]]:
    """Extract all complete RCSP frames (flags, opcode, body) from a byte stream."""
    frames: list[tuple[int, int, bytes]] = []
    idx = 0
    n = len(data)
    while idx < n:
        pos = data.find(RCSP_MAGIC, idx)
        if pos < 0 or pos + 8 > n:
            break
        flags = data[pos + 3]
        opcode = data[pos + 4]
        body_len = struct.unpack(">H", data[pos + 5 : pos + 7])[0]
        end_pos = pos + 7 + body_len
        if end_pos >= n:
            break
        if data[end_pos] == RCSP_END:
            frames.append((flags, opcode, data[pos + 7 : end_pos]))
            idx = end_pos + 1
        else:
            idx = pos + 3
    return frames


def encode_qcy_read(sn: int, cmd_id: int) -> bytes:
    """Build an RCSP 0xFF read request (0xFE 0x01 <cmd_id>) for QCY JL_NEW."""
    if not (0 <= cmd_id <= 0xFF):
        raise ValueError(f"Invalid QCY command id: {cmd_id}")
    return encode_rcsp(OPCODE_CUSTOM, bytes([sn & 0xFF, QCY_CMD_READ_REQ, 0x01, cmd_id]))


def encode_qcy_write(sn: int, cmd_id: int, params: bytes) -> bytes:
    """Build an RCSP 0xFF write request for QCY JL_NEW, blocking dangerous opcodes."""
    if cmd_id in FORBIDDEN_QCY_CMDS:
        raise ValueError(f"Refusing forbidden QCY command 0x{cmd_id:02X}")
    if not (0 <= cmd_id <= 0xFF):
        raise ValueError(f"Invalid QCY command id: {cmd_id}")
    if len(params) > 255:
        raise ValueError("QCY parameter length exceeds 255 bytes")
    return encode_rcsp(OPCODE_CUSTOM, bytes([sn & 0xFF, cmd_id, len(params)]) + params)


def parse_qcy_response(rcsp_body: bytes) -> tuple[int, int, int, bytes]:
    """Parse an RCSP 0xFF response body into (status, sn, cmd_id, params)."""
    if len(rcsp_body) < 4:
        raise ValueError(f"QCY RCSP response too short ({len(rcsp_body)} bytes)")
    status, sn, cmd_id, param_len = rcsp_body[0], rcsp_body[1], rcsp_body[2], rcsp_body[3]
    if len(rcsp_body) < 4 + param_len:
        raise ValueError(
            f"Truncated QCY response for cmd 0x{cmd_id:02X}: expected {param_len}B, got {len(rcsp_body) - 4}B"
        )
    return status, sn, cmd_id, rcsp_body[4 : 4 + param_len]


def _parse_ltvs(blob: bytes) -> dict[int, bytes]:
    ltvs: dict[int, bytes] = {}
    i = 0
    while i < len(blob):
        length = blob[i]
        if length < 1 or i + 1 + length > len(blob):
            break
        ltv_type = blob[i + 1]
        ltvs[ltv_type] = blob[i + 2 : i + 1 + length]
        i += 1 + length
    return ltvs


def parse_target_info(body: bytes) -> dict[str, Any]:
    """Decode an RCSP 0x03 GetTargetInfo response body."""
    if len(body) < 2:
        raise ValueError("GetTargetInfo response too short")
    status, sn = body[0], body[1]
    ltvs = _parse_ltvs(body[2:])
    info: dict[str, Any] = {"status": status, "sn": sn}

    if 0x00 in ltvs and ltvs[0x00]:
        pv = ltvs[0x00][0]
        info["protocol_version"] = f"{pv >> 4}.{pv & 0x0F}"
    if 0x01 in ltvs and ltvs[0x01]:
        info["battery_pct"] = ltvs[0x01][0]
    if 0x02 in ltvs and len(ltvs[0x02]) >= 6:
        info["edr_mac"] = _format_mac(ltvs[0x02][:6])
    if 0x05 in ltvs and len(ltvs[0x05]) >= 2:
        b0, b1 = ltvs[0x05][0], ltvs[0x05][1]
        info["fw_bcd"] = f"{b0 >> 4}.{b0 & 0x0F}.{b1 >> 4}.{b1 & 0x0F}"
    if 0x06 in ltvs and ltvs[0x06]:
        info["sdk_type"] = ltvs[0x06][0]
    if 0x0A in ltvs and len(ltvs[0x0A]) >= 4:
        info["qcy_vid"] = struct.unpack("<H", ltvs[0x0A][:2])[0]
        info["pid"] = struct.unpack(">H", ltvs[0x0A][2:4])[0]
    if 0x0B in ltvs:
        info["auth_key"] = ltvs[0x0B].decode("ascii", errors="replace")
    if 0x0C in ltvs:
        info["pro_code"] = ltvs[0x0C].decode("ascii", errors="replace")
    if 0x0D in ltvs and len(ltvs[0x0D]) >= 4:
        info["mtu_send"], info["mtu_recv"] = struct.unpack(">HH", ltvs[0x0D][:4])
    if 0x11 in ltvs and len(ltvs[0x11]) >= 7:
        info["ble_mac"] = _format_mac(ltvs[0x11][1:7])
    if 0x13 in ltvs and len(ltvs[0x13]) >= 2:
        info["custom_version"] = struct.unpack(">H", ltvs[0x13][:2])[0]
    return info


def parse_adv_info(body: bytes) -> dict[str, Any]:
    """Decode an RCSP 0xC1 GetADVInfo response body."""
    if len(body) < 2:
        raise ValueError("GetADVInfo response too short")
    ltvs = _parse_ltvs(body[2:])
    out: dict[str, Any] = {"status": body[0], "sn": body[1]}
    if 0x00 in ltvs and len(ltvs[0x00]) >= 3:
        out["battery"] = decode_battery(ltvs[0x00][:3])
    if 0x06 in ltvs and len(ltvs[0x06]) >= 6:
        out["sig_vid"] = struct.unpack(">H", ltvs[0x06][0:2])[0]
        out["qcy_vid"] = struct.unpack("<H", ltvs[0x06][2:4])[0]
        out["pid"] = struct.unpack(">H", ltvs[0x06][4:6])[0]
    return out


def decode_battery(params: bytes) -> dict[str, Any]:
    """Decode QCY 0x2F [left, right, case] bytes."""
    if len(params) < 3:
        raise ValueError(f"Battery payload too short ({len(params)} bytes)")
    left, left_chg = _decode_battery_byte(params[0])
    right, right_chg = _decode_battery_byte(params[1])
    case, case_chg = _decode_battery_byte(params[2])
    return {
        "left": left,
        "right": right,
        "case": case,
        "left_charging": left_chg,
        "right_charging": right_chg,
        "case_charging": case_chg,
    }


def decode_firmware(params: bytes) -> str:
    """Decode QCY 0x30 firmware version (3 or 6 bytes)."""
    if len(params) >= 6:
        left = f"{params[0]}.{params[1]}.{params[2]}"
        right = f"{params[3]}.{params[4]}.{params[5]}"
        return left if left == right else f"{left} / {right}"
    if len(params) >= 3:
        return f"{params[0]}.{params[1]}.{params[2]}"
    raise ValueError(f"Firmware payload too short ({len(params)} bytes)")


def decode_name(params: bytes) -> str:
    """Decode QCY 0x18 UTF-8 device name."""
    return params.rstrip(b"\x00").decode("utf-8", errors="replace").strip()


def encode_anc(mode_or_scene: str, strength: str | int | None = None, current_scene: str = "indoor", current_strength: int = 2) -> bytes:
    """Encode a 3-byte QCY 0x17 ANC Setting payload [mode, scene, strength]."""
    key = mode_or_scene.strip().lower().replace("-", "_")
    if key == "off":
        return bytes([ANC_MODE_OFF, 0x00, 0x00])
    if key == "transparency":
        return bytes([ANC_MODE_TRANSPARENCY, 0x01, 0x04])

    if key == "anc":
        scene_name = current_scene if current_scene in ANC_SCENES else "indoor"
    elif key in ANC_SCENES:
        scene_name = key
    else:
        raise ValueError(f"Unknown ANC mode or scene: {mode_or_scene!r}")

    scene_id = ANC_SCENES[scene_name]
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
    return bytes([ANC_MODE_ANC, scene_id, level])


def decode_anc(params: bytes) -> dict[str, Any]:
    """Decode a 3-byte QCY 0x17 ANC Setting payload."""
    if len(params) < 3:
        raise ValueError(f"ANC payload too short ({len(params)} bytes)")
    mode_b, scene_b, strength_b = params[0], params[1], params[2]
    if mode_b == ANC_MODE_ANC:
        mode = "anc"
        scene = ANC_SCENE_BY_ID.get(scene_b, f"scene_{scene_b}")
        strength = strength_b
    elif mode_b == ANC_MODE_OFF:
        mode = "off"
        scene = None
        strength = None
    elif mode_b == ANC_MODE_TRANSPARENCY:
        mode = "transparency"
        scene = None
        strength = strength_b
    else:
        mode = f"unknown_{mode_b}"
        scene = str(scene_b)
        strength = strength_b
    return {
        "mode": mode,
        "scene": scene,
        "strength": strength,
        "raw": params[:3].hex(),
    }


def decode_eq_v2(params: bytes) -> dict[str, Any]:
    """Decode QCY 0x22 parametric EQ v2 response."""
    if len(params) < 3:
        raise ValueError(f"EQ v2 payload too short ({len(params)} bytes)")
    eq_id = params[0]
    master_raw = struct.unpack("<h", params[1:3])[0]
    band_bytes = params[3:]
    bands: list[dict[str, Any]] = []
    for off in range(0, len(band_bytes) - (len(band_bytes) % 7), 7):
        freq, gain_raw, q_raw, btype = struct.unpack("<HhHB", band_bytes[off : off + 7])
        if freq == 0 and btype == 0xFF:
            continue
        bands.append({
            "freq": freq,
            "gain_db": round(gain_raw / 100.0, 2),
            "q": round(q_raw / 100.0, 2),
            "type": btype,
        })
    return {
        "id": eq_id,
        "preset": EQ_PRESET_NAME_BY_ID.get(eq_id, f"preset_{eq_id}"),
        "master_db": round(master_raw / 100.0, 2),
        "bands": bands,
    }


def encode_eq_v2_preset(name: str) -> bytes:
    """Encode a known N20 Pro factory EQ preset for QCY 0x22."""
    key = name.strip().lower().replace("-", "_").replace(" ", "_")
    if key not in EQ_PRESET_BY_NAME:
        raise ValueError(f"Unknown EQ preset {name!r}; expected one of: {', '.join(EQ_PRESET_NAMES)}")
    preset = EQ_PRESET_BY_NAME[key]
    return _encode_eq_v2_raw(preset.preset_id, preset.master_db, preset.bands)


def encode_eq_v2_custom(gains_db: list[float] | tuple[float, ...]) -> bytes:
    """Encode a 10-band custom peaking EQ curve (id=0xFF) for QCY 0x22."""
    if len(gains_db) != len(CUSTOM_EQ_FREQS):
        raise ValueError(f"Expected {len(CUSTOM_EQ_FREQS)} EQ gains, got {len(gains_db)}")
    clamped = [max(CUSTOM_EQ_MIN_DB, min(CUSTOM_EQ_MAX_DB, float(g))) for g in gains_db]
    master_db = -max(0.0, max(clamped))
    bands = tuple(
        EqBand(freq=freq, gain_db=gain, q=CUSTOM_EQ_Q, band_type=CUSTOM_EQ_BAND_TYPE)
        for freq, gain in zip(CUSTOM_EQ_FREQS, clamped)
    )
    return _encode_eq_v2_raw(CUSTOM_EQ_ID, master_db, bands)


def _encode_eq_v2_raw(eq_id: int, master_db: float, bands: tuple[EqBand, ...]) -> bytes:
    buf = bytearray()
    buf.append(eq_id & 0xFF)
    buf.extend(struct.pack("<h", int(master_db * 100.0)))
    for band in bands:
        buf.extend(
            struct.pack(
                "<HhHB",
                int(band.freq),
                int(round(band.gain_db * 100.0)),
                int(round(band.q * 100.0)),
                int(band.band_type) & 0xFF,
            )
        )
    return bytes(buf)


def encode_zero_off(enabled: bool) -> bytes:
    """Encode 0x01=ON / 0x00=OFF (used by QCY 0x23 LDAC and 0x24 Multipoint)."""
    return b"\x01" if enabled else b"\x00"


def encode_two_off(enabled: bool) -> bytes:
    """Encode 0x01=ON / 0x02=OFF (used by QCY 0x10 Sleep Mode and 0x09 Game Mode)."""
    return b"\x01" if enabled else b"\x02"


def decode_zero_off(params: bytes) -> bool:
    if not params:
        raise ValueError("Empty boolean payload")
    return params[0] == 0x01


def decode_two_off(params: bytes) -> bool:
    if not params:
        raise ValueError("Empty boolean payload")
    return params[0] == 0x01


def encode_balance(value: int) -> bytes:
    val = int(value)
    if not (0 <= val <= 100):
        raise ValueError(f"Sound balance must be 0..100, got {val}")
    return bytes([val])


def decode_balance(params: bytes) -> int:
    if not params:
        raise ValueError("Empty balance payload")
    return params[0]


def decode_tone_volume(params: bytes) -> tuple[int, int]:
    if not params:
        raise ValueError("Empty tone volume payload")
    vol = params[0]
    max_vol = params[1] if len(params) >= 2 and params[1] > 0 else 8
    return vol, max_vol


def encode_tone_volume(vol: int, max_vol: int = 8) -> bytes:
    v = max(0, min(max_vol, int(vol)))
    return bytes([v])


def decode_auto_off(params: bytes) -> int:
    """Return auto power-off minutes (0 means disabled / 0xFFFF)."""
    if len(params) < 2:
        raise ValueError(f"Auto-off payload too short ({len(params)} bytes)")
    mins = struct.unpack("<H", params[:2])[0]
    return 0 if mins == 0xFFFF else mins


def encode_auto_off(minutes: int) -> bytes:
    m = int(minutes)
    if m < 0:
        raise ValueError("Auto-off minutes cannot be negative")
    raw = 0xFFFF if m == 0 else min(0xFFFE, m)
    return struct.pack("<HH", raw, 0)


def decode_keys(params: bytes) -> dict[str, str]:
    """Decode QCY 0x2B pairs into {gesture_name: action_name} (ignoring 0x41+ unknown slots)."""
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
