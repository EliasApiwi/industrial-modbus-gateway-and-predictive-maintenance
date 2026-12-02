"""Data sources for the SCADA dashboard.

Both sources return the same `Snapshot`, built from the 20-register image that
the edge node serves on Modbus TCP (:502) and publishes over MQTT:

  offset 0..9   -> 40001..40010 : slave snapshot (VFD / energy meter, RS-485)
  offset 10..19 -> 40011..40020 : edge-computed condition indicators

`ModbusTcpSource` talks to real hardware. `SimulatedAssetSource` is a
physics-shaped fallback for demos and CI: it is always labelled as simulated in
the UI and must not be presented as plant data.
"""

from __future__ import annotations

import math
import time
from dataclasses import dataclass, field

import numpy as np

from iso10816 import (
    ISO_LIMITS,
    FaultAssessment,
    classify,
    iso_zone,
    phase_unbalance_pct,
    remaining_useful_life_h,
)

# (offset, key, label, unit, scale, access, group)
REGISTER_MAP: list[tuple[int, str, str, str, float, str, str]] = [
    (0, "ua", "Line voltage L1", "V", 0.1, "R", "Electrical"),
    (1, "ub", "Line voltage L2", "V", 0.1, "R", "Electrical"),
    (2, "uc", "Line voltage L3", "V", 0.1, "R", "Electrical"),
    (3, "ia", "Current L1", "A", 0.01, "R", "Electrical"),
    (4, "ib", "Current L2", "A", 0.01, "R", "Electrical"),
    (5, "ic", "Current L3", "A", 0.01, "R", "Electrical"),
    (6, "f_vfd", "VFD output frequency", "Hz", 0.01, "R", "Drive"),
    (7, "speed_rpm", "Motor speed", "rpm", 1.0, "R", "Drive"),
    (8, "t_bearing", "Bearing temperature", "°C", 0.1, "R", "Thermal"),
    (9, "t_winding", "Winding temperature", "°C", 0.1, "R", "Thermal"),
    (10, "vib_rms", "Vibration RMS velocity", "mm/s", 0.01, "R/W", "Condition"),
    (11, "vib_crest", "Vibration crest factor", "—", 0.01, "R/W", "Condition"),
    (12, "i_crest", "Current crest factor", "—", 0.01, "R/W", "Condition"),
    (13, "band_1x", "1x band amplitude", "mm/s", 0.01, "R/W", "Condition"),
    (14, "band_2x", "2x band amplitude", "mm/s", 0.01, "R/W", "Condition"),
    (15, "band_hf", "Bearing band (4x..15x)", "mm/s", 0.01, "R/W", "Condition"),
    (16, "i_unbalance", "Current unbalance", "%", 0.01, "R/W", "Condition"),
    (17, "iso_zone_code", "ISO 10816-3 zone (0=A..3=D)", "code", 1.0, "R/W", "Status"),
    (18, "fault_code", "Fault class (see README)", "code", 1.0, "R/W", "Status"),
    (19, "alarm_bits", "Alarm bitmap (warn/trip/fault)", "bits", 1.0, "R/W", "Status"),
]

_FS = 2000.0          # simulation sample rate, matches firmware window pacing
_BASE_F0 = 29.42      # 1765 rpm running speed on a 4-pole motor at 50 Hz


@dataclass
class Snapshot:
    registers: list[int]
    values: dict[str, float]
    zone: str
    fault: FaultAssessment
    source: str
    timestamp: float = field(default_factory=time.time)
    waveform_t: np.ndarray | None = None
    waveform: np.ndarray | None = None
    spectrum_f: np.ndarray | None = None
    spectrum_a: np.ndarray | None = None
    trend_days: np.ndarray | None = None
    trend_rms: np.ndarray | None = None
    rul_hours: float | None = None


def _decode(raw: list[int], group: str) -> Snapshot:
    values = {key: raw[offset] * scale for offset, key, _, _, scale, _, _ in REGISTER_MAP}
    fault = classify(
        values["band_1x"], values["band_2x"], values["band_hf"], values["i_unbalance"], group
    )
    return Snapshot(
        registers=raw,
        values=values,
        zone=iso_zone(values["vib_rms"], group),
        fault=fault,
        source="live",
    )


class ModbusTcpSource:
    """Read the edge node's holding-register image over Modbus TCP."""

    def __init__(self, host: str, port: int = 502, slave_id: int = 1,
                 group: str = "group2-rigid") -> None:
        self.host = host
        self.port = port
        self.slave_id = slave_id
        self.group = group

    def read(self) -> Snapshot:
        try:
            from pymodbus.client import ModbusTcpClient
        except ImportError as exc:  # pragma: no cover - environment dependent
            raise RuntimeError("pymodbus is not installed: pip install pymodbus") from exc

        client = ModbusTcpClient(self.host, port=self.port, timeout=1.0)
        try:
            if not client.connect():
                raise ConnectionError(f"no TCP connection to {self.host}:{self.port}")
            try:
                rr = client.read_holding_registers(0, count=len(REGISTER_MAP),
                                                   slave=self.slave_id)
            except TypeError:  # pymodbus < 3.7 used `unit=`
                rr = client.read_holding_registers(0, len(REGISTER_MAP),
                                                   unit=self.slave_id)
            if rr is None or rr.isError():
                raise ConnectionError(f"Modbus error: {rr}")
            raw = list(rr.registers)[: len(REGISTER_MAP)]
        finally:
            client.close()

        if len(raw) < len(REGISTER_MAP):
            raise ConnectionError(f"short register response: {len(raw)} registers")
        return _decode(raw, self.group)


class SimulatedAssetSource:
    """Physics-shaped demo data for a 37 kW pump (ISO group 2, rigid mount).

    Degradation ramps 0 -> 1 over a 10 minute wall-clock cycle so the UI moves;
    the waveform, bands and trend are mutually consistent (the FFT peak heights
    are the amplitudes that feed the classifier). Clearly flagged as simulated.
    """

    def __init__(self, group: str = "group2-rigid", cycle_s: float = 600.0) -> None:
        self.group = group
        self.cycle_s = cycle_s

    def read(self) -> Snapshot:
        now = time.time()
        phase = (now % self.cycle_s) / self.cycle_s
        d = 0.25 + 0.70 * phase  # degradation fraction 0.25..0.95

        rng = np.random.default_rng(int(now) // 5)
        f0 = _BASE_F0 + rng.normal(0.0, 0.02)
        amp_1x = 0.90 + 3.10 * d
        amp_2x = 0.25 + 0.95 * d
        amp_hf = 0.14 + 1.30 * d * d

        n = 4096
        t = np.arange(n) / _FS
        w = 2.0 * math.pi
        x = (
            amp_1x * math.sqrt(2.0) * np.sin(w * f0 * t)
            + amp_2x * math.sqrt(2.0) * np.sin(w * 2.0 * f0 * t + 0.35)
            + amp_hf * math.sqrt(2.0) * (0.6 * np.sin(w * 8.0 * f0 * t)
                                         + 0.4 * np.sin(w * 12.0 * f0 * t + 1.1))
        )
        x += rng.normal(0.0, 0.05, n)

        vib_rms = float(np.sqrt(np.mean(x * x)))
        crest = float(np.max(np.abs(x)) / max(vib_rms, 1e-9))

        ia = 12.1 + 0.4 * d
        ib = 12.1
        ic = 12.1 - 0.25 * d + 0.9 * d * d
        unbalance = phase_unbalance_pct(ia, ib, ic)

        raw = [0] * len(REGISTER_MAP)
        raw[0] = int(round(401.0 / 0.1))
        raw[1] = int(round(399.5 / 0.1))
        raw[2] = int(round(400.8 / 0.1))
        raw[3] = int(round(ia / 0.01))
        raw[4] = int(round(ib / 0.01))
        raw[5] = int(round(ic / 0.01))
        raw[6] = int(round(f0 / 0.01))
        raw[7] = int(round(f0 * 60.0))
        raw[8] = int(round((58.0 + 22.0 * d) / 0.1))
        raw[9] = int(round((71.0 + 18.0 * d) / 0.1))
        # CT channel: 50 Hz line current with a growing 5th harmonic and noise.
        f_line = 50.0
        i_wave = 12.1 * math.sqrt(2.0) * (
            np.sin(2.0 * math.pi * f_line * t)
            + (0.02 + 0.09 * d) * np.sin(2.0 * math.pi * 5.0 * f_line * t + 0.7)
        )
        i_wave += rng.normal(0.0, 0.15, n)
        i_crest = float(np.max(np.abs(i_wave)) / np.sqrt(np.mean(i_wave * i_wave)))

        raw[10] = int(round(vib_rms / 0.01))
        raw[11] = int(round(crest / 0.01))
        raw[12] = int(round(i_crest / 0.01))
        raw[13] = int(round(amp_1x / 0.01))
        raw[14] = int(round(amp_2x / 0.01))
        raw[15] = int(round(amp_hf / 0.01))
        raw[16] = int(round(unbalance / 0.01))

        fault = classify(amp_1x, amp_2x, amp_hf, unbalance, self.group)
        zone = iso_zone(vib_rms, self.group)
        raw[17] = "ABCD".index(zone)
        raw[18] = fault.code

        # 120-day trend ending at today's reading, exponential growth.
        today = 120.0
        days = np.arange(0.0, today + 0.5, 1.0)
        growth = 0.0055
        trend = vib_rms * np.exp(-growth * (today - days))
        trend += rng.normal(0.0, 0.015, days.size)

        _ab, _bc, cd = ISO_LIMITS[self.group]
        rul_h = remaining_useful_life_h(days * 24.0, trend, cd)
        raw[19] = (0b001 if zone == "C" else 0) | (0b010 if zone == "D" else 0) | (
            0b100 if fault.code else 0
        )

        snap = _decode(raw, self.group)
        snap.source = "simulated"
        spec = np.fft.rfft(x)
        snap.waveform_t = t[: 2 * int(_FS // 10)]  # 200 ms window for plotting
        snap.waveform = x[: snap.waveform_t.size]
        snap.spectrum_f = np.fft.rfftfreq(n, 1.0 / _FS)
        snap.spectrum_a = 2.0 * np.abs(spec) / n
        snap.trend_days = days
        snap.trend_rms = trend
        snap.rul_hours = rul_h
        return snap


def make_source(mode: str, host: str, port: int, slave_id: int, group: str):
    if mode == "Live Modbus TCP":
        return ModbusTcpSource(host, port, slave_id, group)
    return SimulatedAssetSource(group)
