# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 杨振
"""Loop a short PCM buffer on the Windows output device and follow its clock."""
from __future__ import annotations

import ctypes as ct
import sys

from ..core.models import OUTPUT_FPS

SAMPLE_RATE = 48_000
SAMPLE_BYTES = 4  # Two interleaved signed 16-bit channels.
SAMPLES_PER_FRAME = SAMPLE_RATE // OUTPUT_FPS
BYTES_PER_FRAME = SAMPLES_PER_FRAME * SAMPLE_BYTES

_WAVE_MAPPER = 0xFFFFFFFF
_WHDR_BEGINLOOP = 4
_WHDR_ENDLOOP = 8
_WHDR_PREPARED = 2
_TIME_MS, _TIME_SAMPLES, _TIME_BYTES = 1, 2, 4


class _WaveFormat(ct.Structure):
    _pack_ = 1
    _fields_ = [
        ("format", ct.c_uint16), ("channels", ct.c_uint16), ("rate", ct.c_uint32),
        ("bytes_per_second", ct.c_uint32), ("block_align", ct.c_uint16),
        ("bits_per_sample", ct.c_uint16), ("extra_size", ct.c_uint16),
    ]


class _WaveHeader(ct.Structure):
    _fields_ = [
        ("data", ct.c_void_p), ("length", ct.c_uint32), ("recorded", ct.c_uint32),
        ("user", ct.c_size_t), ("flags", ct.c_uint32), ("loops", ct.c_uint32),
        ("next", ct.c_void_p), ("reserved", ct.c_size_t),
    ]


class _WaveTime(ct.Structure):
    # MMTIME has a DWORD type followed by an eight-byte union.
    _fields_ = [("unit", ct.c_uint32), ("value", ct.c_uint32), ("padding", ct.c_uint32)]


class PreviewAudio:
    def __init__(self) -> None:
        self._api = None
        self._handle = ct.c_void_p()
        self._header = _WaveHeader()
        self._buffer = None
        self._start = 0

    def play(self, pcm: bytes, start_frame: int = 0) -> bool:
        self.stop()
        if not pcm or sys.platform != "win32":
            return False
        if self._api is None:
            try:
                self._api = ct.WinDLL("winmm.dll")
            except OSError:
                return False
        fmt = _WaveFormat(1, 2, SAMPLE_RATE, SAMPLE_RATE * SAMPLE_BYTES, SAMPLE_BYTES, 16, 0)
        device = ct.c_void_p()
        if self._api.waveOutOpen(ct.byref(device), _WAVE_MAPPER, ct.byref(fmt), None, None, 0):
            return False

        # Rotate the loop on unmute. Keep the memory alive until the driver returns it.
        self._handle = device
        self._start = start_frame
        offset = start_frame * BYTES_PER_FRAME
        self._buffer = ct.create_string_buffer(pcm[offset:] + pcm[:offset], len(pcm))
        header = self._header = _WaveHeader(ct.addressof(self._buffer), len(pcm))
        if self._api.waveOutPrepareHeader(device, ct.byref(header), ct.sizeof(header)):
            self.stop()
            return False
        header.flags |= _WHDR_BEGINLOOP | _WHDR_ENDLOOP
        header.loops = 0xFFFFFFFF
        if self._api.waveOutWrite(device, ct.byref(header), ct.sizeof(header)):
            self.stop()
            return False
        return True

    def frame(self) -> int | None:
        if not self._handle:
            return None
        position = _WaveTime(_TIME_SAMPLES)
        if self._api.waveOutGetPosition(self._handle, ct.byref(position), ct.sizeof(position)):
            return None
        if position.unit == _TIME_SAMPLES:
            elapsed = position.value // SAMPLES_PER_FRAME
        elif position.unit == _TIME_BYTES:
            elapsed = position.value // BYTES_PER_FRAME
        elif position.unit == _TIME_MS:
            elapsed = position.value * OUTPUT_FPS // 1000
        else:
            return None
        return self._start + elapsed

    def stop(self) -> None:
        if not self._handle:
            return
        self._api.waveOutReset(self._handle)
        if self._header.flags & _WHDR_PREPARED:
            self._api.waveOutUnprepareHeader(
                self._handle, ct.byref(self._header), ct.sizeof(self._header)
            )
        self._api.waveOutClose(self._handle)
        self._handle = ct.c_void_p()
        self._buffer = None
