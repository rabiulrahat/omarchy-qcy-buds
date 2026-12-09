"""Classic Bluetooth RFCOMM channel 1 (JL_SPP) transport and discovery."""

from __future__ import annotations

import errno
import fcntl
import os
import re
import select
import socket
import subprocess
import tempfile
import time
from typing import Any

from openrcsp_sdk import protocol as P
from openrcsp_sdk import qcy_jl_new as Q

from . import protocol

MAC_RE = re.compile(r"^([0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}$")


def validate_mac(mac: str) -> str:
    cleaned = mac.strip().upper()
    if not MAC_RE.match(cleaned):
        raise ValueError(f"Invalid Bluetooth MAC address: {mac!r}")
    return cleaned


def _run_bluetoothctl(args: list[str], timeout: float = 3.0) -> str:
    try:
        res = subprocess.run(
            ["bluetoothctl", *args],
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
        return res.stdout or ""
    except (OSError, subprocess.TimeoutExpired):
        return ""


def _parse_bt_info(text: str) -> dict[str, Any]:
    name = ""
    modalias = ""
    connected = False
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("Name:"):
            name = s.split(":", 1)[1].strip()
        elif s.startswith("Alias:") and not name:
            name = s.split(":", 1)[1].strip()
        elif s.startswith("Modalias:"):
            modalias = s.split(":", 1)[1].strip()
        elif s.startswith("Connected:"):
            connected = s.split(":", 1)[1].strip().lower() == "yes"
    return {"name": name, "modalias": modalias, "connected": connected}


def discover_qcy_device(preferred_mac: str | None = None) -> tuple[str, str] | None:
    """Find a connected JieLi/QCY device via bluetoothctl."""
    env_mac = preferred_mac or os.environ.get("QCY_MAC")
    if env_mac:
        mac = validate_mac(env_mac)
        info = _parse_bt_info(_run_bluetoothctl(["info", mac]))
        if info["connected"]:
            return mac, info["name"] or "QCY Earbuds"
        return None

    out = _run_bluetoothctl(["devices", "Connected"])
    candidates: list[tuple[str, str, bool]] = []
    for line in out.splitlines():
        parts = line.strip().split(None, 2)
        if len(parts) >= 2 and parts[0] == "Device" and MAC_RE.match(parts[1]):
            mac = parts[1].upper()
            label = parts[2].strip() if len(parts) > 2 else ""
            info = _parse_bt_info(_run_bluetoothctl(["info", mac]))
            if not info["connected"]:
                continue
            name = info["name"] or label or mac
            is_jieli = "v05D6" in info["modalias"].upper()
            is_qcy = "QCY" in name.upper()
            if is_jieli or is_qcy:
                candidates.append((mac, name, is_jieli and is_qcy))

    if not candidates:
        return None
    candidates.sort(key=lambda item: not item[2])
    mac, name, _ = candidates[0]
    return mac, name


def is_bt_connected(mac: str) -> bool:
    """Return True when BlueZ reports the target MAC is currently connected."""
    target = validate_mac(mac)
    return bool(_parse_bt_info(_run_bluetoothctl(["info", target]))["connected"])


def reconnect_bt_device(mac: str, *, drop_wait: float = 2.5, timeout: float = 15.0) -> bool:
    """Wait briefly for a radio reboot drop, then actively reclaim the BT link."""
    target = validate_mac(mac)
    start = time.monotonic()
    deadline = start + max(0.0, timeout)
    drop_deadline = min(start + max(0.0, drop_wait), deadline)

    dropped = not is_bt_connected(target)
    while not dropped and time.monotonic() < drop_deadline:
        time.sleep(0.3)
        if not is_bt_connected(target):
            dropped = True
            break

    if not dropped:
        return True

    while time.monotonic() < deadline:
        _run_bluetoothctl(["connect", target], timeout=4.0)
        if is_bt_connected(target):
            return True
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            break
        time.sleep(min(0.5, remaining))
    return is_bt_connected(target)


def find_ldac_card_profile(pactl_cards_output: str, mac: str) -> tuple[str, str] | None:
    """Parse `pactl list cards` output to find an available inactive LDAC profile."""
    card_name = f"bluez_card.{validate_mac(mac).replace(':', '_')}"
    in_card = False
    in_profiles = False
    candidates: list[str] = []
    active_profile = ""

    for line in pactl_cards_output.splitlines():
        s = line.strip()
        if line.startswith("Card #"):
            if in_card:
                break
            in_profiles = False
            continue
        if s == f"Name: {card_name}":
            in_card = True
            continue
        if not in_card:
            continue
        if s == "Profiles:":
            in_profiles = True
            continue
        if s.startswith("Active Profile:"):
            in_profiles = False
            active_profile = s.split(":", 1)[1].strip()
            continue
        if s.startswith(("Properties:", "Ports:", "Driver:", "Owner Module:")):
            in_profiles = False
            continue
        if in_profiles and ":" in s:
            low = s.lower()
            if "codec ldac" in low and "available: yes" in low:
                prof = s.split(":", 1)[0].strip()
                if prof:
                    candidates.append(prof)

    if candidates and candidates[0] != active_profile:
        return card_name, candidates[0]
    return None


def prefer_ldac_audio_profile(mac: str, wait_sec: float = 1.0) -> bool:
    """Best-effort switch of PipeWire card profile to LDAC after reconnect."""
    if wait_sec > 0:
        time.sleep(wait_sec)
    try:
        res = subprocess.run(
            ["pactl", "list", "cards"],
            capture_output=True,
            text=True,
            timeout=2.0,
            check=False,
        )
        match = find_ldac_card_profile(res.stdout or "", mac)
        if match is None:
            return False
        card_name, profile_name = match
        set_res = subprocess.run(
            ["pactl", "set-card-profile", card_name, profile_name],
            capture_output=True,
            text=True,
            timeout=2.0,
            check=False,
        )
        return set_res.returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


class QcyRfcommClient:
    """Serialized RFCOMM channel 1 client using openrcsp_sdk FrameDecoder."""

    def __init__(self, mac: str, channel: int = 1, timeout: float = 6.0) -> None:
        self.mac = validate_mac(mac)
        self.channel = channel
        self.timeout = timeout
        self._sn = 1
        self._sock: socket.socket | None = None
        self._lock_fd: int | None = None
        self._decoder = P.FrameDecoder()
        self._rx_frames: list[P.Frame] = []

    def _next_sn(self) -> int:
        sn = self._sn
        self._sn = (self._sn + 1) & 0xFF
        return sn

    def __enter__(self) -> QcyRfcommClient:
        runtime_dir = os.environ.get("XDG_RUNTIME_DIR", "").strip()
        if runtime_dir and os.path.isdir(runtime_dir):
            lock_path = os.path.join(runtime_dir, "qcy-ctl.lock")
        else:
            lock_path = os.path.join(tempfile.gettempdir(), f"qcy-ctl-{os.getuid()}.lock")
        fd = os.open(lock_path, os.O_CREAT | os.O_RDWR, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX)
        except Exception:
            os.close(fd)
            raise
        self._lock_fd = fd

        try:
            self._open_socket()
        except Exception:
            self._release_lock()
            raise
        return self

    def _open_socket(self) -> None:
        transient = {
            errno.EBUSY,
            errno.EAGAIN,
            errno.ECONNRESET,
            errno.ECONNREFUSED,
            errno.ETIMEDOUT,
            errno.EHOSTDOWN,
        }
        sock: socket.socket | None = None
        last_err: OSError | None = None
        for attempt in range(4):
            candidate = socket.socket(socket.AF_BLUETOOTH, socket.SOCK_STREAM, socket.BTPROTO_RFCOMM)
            candidate.settimeout(self.timeout)
            try:
                candidate.connect((self.mac, self.channel))
                sock = candidate
                break
            except OSError as exc:
                candidate.close()
                last_err = exc
                if (isinstance(exc, TimeoutError) or exc.errno in transient) and attempt < 3:
                    time.sleep(0.5 * (attempt + 1))
                    continue
                raise
        if sock is None:
            assert last_err is not None
            raise last_err
        sock.settimeout(2.0)
        self._sock = sock
        self._decoder.reset()
        self._rx_frames.clear()

    def _close_socket(self) -> None:
        if self._sock is not None:
            try:
                self._sock.close()
            except OSError:
                pass
            self._sock = None

    def reconnect_after_radio_restart(
        self,
        *,
        prefer_ldac: bool = False,
        drop_wait: float = 2.5,
        timeout: float = 15.0,
    ) -> bool:
        """Close RFCOMM, reclaim the BT connection after radio reboot, and reopen RFCOMM."""
        self._close_socket()
        if not reconnect_bt_device(self.mac, drop_wait=drop_wait, timeout=timeout):
            return False
        if prefer_ldac:
            prefer_ldac_audio_profile(self.mac)
        time.sleep(0.4)
        try:
            self._open_socket()
        except OSError:
            return False
        return True

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        self._close_socket()
        self._release_lock()

    def _release_lock(self) -> None:
        if self._lock_fd is not None:
            try:
                fcntl.flock(self._lock_fd, fcntl.LOCK_UN)
            except OSError:
                pass
            try:
                os.close(self._lock_fd)
            except OSError:
                pass
            self._lock_fd = None

    def _pump_frames(self, wait_slice: float) -> bool:
        if self._sock is None:
            return False
        readable, _, _ = select.select([self._sock], [], [], wait_slice)
        if not readable:
            return True
        chunk = self._sock.recv(4096)
        if not chunk:
            return False
        self._rx_frames.extend(self._decoder.feed(chunk))
        return True

    def _exchange(
        self,
        frame_bytes: bytes,
        expected_opcode: int,
        expected_sn: int | None = None,
        wait_timeout: float = 1.8,
        expected_qcy_cmd: int | None = None,
    ) -> P.Frame | None:
        if self._sock is None:
            raise RuntimeError("RFCOMM socket is not connected")
        self._rx_frames.clear()
        self._sock.sendall(frame_bytes)
        deadline = time.monotonic() + wait_timeout
        while True:
            while self._rx_frames:
                frame = self._rx_frames.pop(0)
                if frame.is_command or frame.opcode != expected_opcode:
                    continue
                if expected_sn is not None and frame.sn != expected_sn:
                    continue
                if expected_opcode == P.CMD_CUSTOM and expected_qcy_cmd is not None:
                    if frame.status != 0:
                        return frame
                    try:
                        cmd_id, _ = Q.decode_item(frame.payload)
                    except ValueError:
                        continue
                    if cmd_id != expected_qcy_cmd:
                        continue
                return frame
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return None
            if not self._pump_frames(min(0.25, remaining)):
                return None

    def read_target_info(self) -> dict[str, Any] | None:
        sn = self._next_sn()
        raw = P.encode_command(P.CMD_GET_TARGET_INFO, b"\xff\xff\xff\xff\x00", sn=sn, has_response=True)
        frame = self._exchange(raw, P.CMD_GET_TARGET_INFO, expected_sn=sn, wait_timeout=1.5)
        if frame is None:
            return None
        ltvs = {attr.type: attr.data for attr in P.parse_ltv(frame.payload)}
        info = protocol.decode_target_info_ltvs(ltvs)
        info["status"] = frame.status
        info["sn"] = frame.sn
        return info

    def read_qcy(self, cmd_id: int, wait_timeout: float = 1.8) -> bytes | None:
        for attempt in range(2):
            sn = self._next_sn()
            raw = Q.encode_read_frame(cmd_id, sn=sn)
            frame = self._exchange(
                raw,
                P.CMD_CUSTOM,
                expected_sn=sn,
                wait_timeout=wait_timeout,
                expected_qcy_cmd=cmd_id,
            )
            if frame is not None:
                if frame.status != 0:
                    return None
                _, params = Q.decode_item(frame.payload)
                return params
            if attempt == 0:
                time.sleep(0.1)
        return None

    def write_qcy(
        self,
        cmd_id: int,
        params: bytes,
        wait_timeout: float = 2.5,
        wait_notify_timeout: float = 0.0,
    ) -> None:
        """Send a QCY JL_NEW write frame, waiting for matching SN ack and optional push."""
        if self._sock is None:
            raise RuntimeError("RFCOMM socket is not connected")
        sn = self._next_sn()
        raw = Q.encode_write_frame(cmd_id, params, sn=sn)
        self._rx_frames.clear()
        self._sock.sendall(raw)
        ack_seen = False
        notify_seen = False
        ack_deadline = time.monotonic() + wait_timeout
        notify_deadline: float | None = None
        while True:
            while self._rx_frames:
                frame = self._rx_frames.pop(0)
                if not frame.is_command and frame.opcode == P.CMD_CUSTOM and frame.sn == sn:
                    ack_seen = True
                    if wait_notify_timeout <= 0:
                        return
                    if notify_deadline is None:
                        notify_deadline = time.monotonic() + wait_notify_timeout
                elif (
                    frame.is_command
                    and frame.opcode == P.CMD_CUSTOM
                    and len(frame.payload) >= 2
                    and frame.payload[0] == cmd_id
                ):
                    notify_seen = True
                    if ack_seen:
                        return
            now = time.monotonic()
            if ack_seen and wait_notify_timeout > 0:
                if notify_seen or (notify_deadline is not None and now >= notify_deadline):
                    return
                remaining = notify_deadline - now
            else:
                if now >= ack_deadline:
                    return
                remaining = ack_deadline - now
            if not self._pump_frames(min(0.25, max(0.01, remaining))):
                return

    def read_battery(self) -> dict[str, Any]:
        batt_raw = self.read_qcy(protocol.QCY_CMD_BATTERY)
        anc_raw = self.read_qcy(protocol.QCY_CMD_ANC)
        return {
            "battery": protocol.decode_battery(batt_raw) if batt_raw else None,
            "anc": protocol.decode_anc(anc_raw) if anc_raw else None,
        }

    def read_status(self, include_keys: bool = False, fallback_name: str = "QCY MeloBuds N20 Pro") -> dict[str, Any]:
        batt_raw = self.read_qcy(protocol.QCY_CMD_BATTERY)
        fw_raw = self.read_qcy(protocol.QCY_CMD_FIRMWARE)
        name_raw = self.read_qcy(protocol.QCY_CMD_RENAME)
        anc_raw = self.read_qcy(protocol.QCY_CMD_ANC)
        env_raw = self.read_qcy(protocol.QCY_CMD_ENV_ADAPT)
        eq_raw = self.read_qcy(protocol.QCY_CMD_EQ_V2)
        ldac_raw = self.read_qcy(protocol.QCY_CMD_LDAC)
        mp_raw = self.read_qcy(protocol.QCY_CMD_MULTIPOINT)
        sleep_raw = self.read_qcy(protocol.QCY_CMD_SLEEP_MODE)
        bal_raw = self.read_qcy(protocol.QCY_CMD_BALANCE)
        tone_raw = self.read_qcy(protocol.QCY_CMD_TONE_VOLUME)
        auto_off_raw = self.read_qcy(protocol.QCY_CMD_AUTO_OFF)
        game_raw = self.read_qcy(protocol.QCY_CMD_GAME_CONFIG)

        tone_vol, tone_max = protocol.decode_tone_volume(tone_raw) if tone_raw else (None, 8)
        status: dict[str, Any] = {
            "connected": True,
            "error": "",
            "mac": self.mac,
            "name": protocol.decode_name(name_raw) if name_raw else fallback_name,
            "firmware": protocol.decode_firmware(fw_raw) if fw_raw else "",
            "battery": protocol.decode_battery(batt_raw) if batt_raw else {
                "left": None,
                "right": None,
                "case": None,
                "left_charging": False,
                "right_charging": False,
                "case_charging": False,
            },
            "anc": protocol.decode_anc(anc_raw) if anc_raw else {"mode": "unknown", "scene": None, "strength": None, "raw": ""},
            "adaptive_env": protocol.decode_zero_off(env_raw) if env_raw else False,
            "eq": protocol.decode_eq_v2(eq_raw) if eq_raw else {"id": None, "preset": "unknown", "master_db": 0.0, "bands": []},
            "ldac": protocol.decode_zero_off(ldac_raw) if ldac_raw else False,
            "multipoint": protocol.decode_zero_off(mp_raw) if mp_raw else False,
            "sleep_mode": protocol.decode_two_off(sleep_raw) if sleep_raw else False,
            "balance": protocol.decode_balance(bal_raw) if bal_raw else 50,
            "tone_volume": tone_vol if tone_vol is not None else 0,
            "tone_volume_max": tone_max,
            "auto_off_min": protocol.decode_auto_off(auto_off_raw) if auto_off_raw else 0,
            "game_mode": bool(game_raw and game_raw[0] != 0),
        }
        if include_keys:
            keys_raw = self.read_qcy(protocol.QCY_CMD_KEYS)
            status["keys"] = protocol.decode_keys(keys_raw) if keys_raw else {}
        return status
