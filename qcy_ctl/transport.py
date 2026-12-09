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


class QcyRfcommClient:
    """Serialized RFCOMM channel 1 client for JieLi RCSP + QCY JL_NEW."""

    def __init__(self, mac: str, channel: int = 1, timeout: float = 6.0) -> None:
        self.mac = validate_mac(mac)
        self.channel = channel
        self.timeout = timeout
        self._sn = 1
        self._sock: socket.socket | None = None
        self._lock_fd: int | None = None
        self._rx_buf = bytearray()
        self._rx_frames: list[tuple[int, int, bytes]] = []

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
                self._release_lock()
                raise
        if sock is None:
            self._release_lock()
            assert last_err is not None
            raise last_err
        sock.settimeout(2.0)
        self._sock = sock
        self._rx_buf.clear()
        self._rx_frames.clear()
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        if self._sock is not None:
            try:
                self._sock.close()
            except OSError:
                pass
            self._sock = None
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
        self._rx_buf.extend(chunk)
        idx = 0
        n = len(self._rx_buf)
        while idx < n:
            pos = self._rx_buf.find(protocol.RCSP_MAGIC, idx)
            if pos < 0:
                idx = max(idx, n - 2)
                break
            if pos + 8 > n:
                idx = pos
                break
            flags = self._rx_buf[pos + 3]
            opcode = self._rx_buf[pos + 4]
            body_len = (self._rx_buf[pos + 5] << 8) | self._rx_buf[pos + 6]
            end_pos = pos + 7 + body_len
            if end_pos >= n:
                idx = pos
                break
            if self._rx_buf[end_pos] == protocol.RCSP_END:
                self._rx_frames.append((flags, opcode, bytes(self._rx_buf[pos + 7 : end_pos])))
                idx = end_pos + 1
            else:
                idx = pos + 3
        if idx > 0:
            del self._rx_buf[:idx]
        return True

    def _exchange(
        self,
        frame: bytes,
        expected_opcode: int,
        expected_sn: int | None = None,
        wait_timeout: float = 1.8,
        expected_qcy_cmd: int | None = None,
    ) -> bytes | None:
        if self._sock is None:
            raise RuntimeError("RFCOMM socket is not connected")
        self._rx_frames.clear()
        self._sock.sendall(frame)
        deadline = time.monotonic() + wait_timeout
        while True:
            while self._rx_frames:
                flags, opcode, body = self._rx_frames.pop(0)
                if (flags & 0x80) != 0:
                    continue
                if opcode != expected_opcode:
                    continue
                if expected_opcode == protocol.OPCODE_CUSTOM and expected_qcy_cmd is not None:
                    if len(body) >= 4:
                        sn = body[1]
                        cmd = body[2]
                        if (expected_sn is None or sn == expected_sn) and cmd == expected_qcy_cmd:
                            return body
                    continue
                if expected_sn is not None and len(body) >= 2 and body[1] != expected_sn:
                    continue
                return body
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return None
            if not self._pump_frames(min(0.25, remaining)):
                return None

    def read_target_info(self) -> dict[str, Any] | None:
        sn = self._next_sn()
        frame = protocol.encode_rcsp(protocol.OPCODE_TARGET_INFO, bytes([sn, 0xFF, 0xFF, 0xFF, 0xFF, 0x00]))
        body = self._exchange(frame, protocol.OPCODE_TARGET_INFO, expected_sn=sn, wait_timeout=1.5)
        if body is None:
            return None
        return protocol.parse_target_info(body)

    def read_qcy(self, cmd_id: int, wait_timeout: float = 1.8) -> bytes | None:
        for attempt in range(2):
            sn = self._next_sn()
            frame = protocol.encode_qcy_read(sn, cmd_id)
            body = self._exchange(
                frame,
                protocol.OPCODE_CUSTOM,
                expected_sn=sn,
                wait_timeout=wait_timeout,
                expected_qcy_cmd=cmd_id,
            )
            if body is not None:
                status, _, _, params = protocol.parse_qcy_response(body)
                if status != 0:
                    return None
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
        frame = protocol.encode_qcy_write(sn, cmd_id, params)
        self._rx_frames.clear()
        self._sock.sendall(frame)
        ack_seen = False
        notify_seen = False
        ack_deadline = time.monotonic() + wait_timeout
        notify_deadline: float | None = None
        while True:
            while self._rx_frames:
                flags, opcode, body = self._rx_frames.pop(0)
                if (flags & 0x80) == 0 and opcode == protocol.OPCODE_CUSTOM and len(body) >= 2 and body[1] == sn:
                    ack_seen = True
                    if wait_notify_timeout <= 0:
                        return
                    if notify_deadline is None:
                        notify_deadline = time.monotonic() + wait_notify_timeout
                elif (flags & 0x80) != 0 and opcode == protocol.OPCODE_CUSTOM and len(body) >= 3 and body[1] == cmd_id:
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
