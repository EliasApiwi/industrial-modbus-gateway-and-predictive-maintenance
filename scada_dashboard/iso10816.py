"""ISO 10816-3 severity and fault-signature logic for the SCADA dashboard.

Mirrors firmware_esp32/src/core/condition_monitor.cpp so the operator view and
the edge node agree on zone boundaries and fault names.

Thresholds are the published ISO 10816-3:1998 Table 2 evaluation-group
boundaries (mm/s RMS). The 3 % current-unbalance limit is NEMA MG-1.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Literal

# ---------------------------------------------------------------------------
# ISO 10816-3 evaluation groups and zone boundaries (mm/s RMS)
# ---------------------------------------------------------------------------
ISO_LIMITS: dict[str, tuple[float, float, float]] = {
    # group: (A/B, B/C, C/D)
    "group1-rigid": (2.3, 4.5, 7.1),      # large machines > 300 kW
    "group1-flexible": (3.5, 7.1, 11.0),
    "group2-rigid": (1.4, 2.8, 4.5),      # medium machines 15..300 kW
    "group2-flexible": (2.3, 4.5, 7.1),
}

ISO_GROUP_LABELS = {
    "group1-rigid": "Group 1 · large · rigid",
    "group1-flexible": "Group 1 · large · flexible",
    "group2-rigid": "Group 2 · medium · rigid",
    "group2-flexible": "Group 2 · medium · flexible",
}

NEMA_UNBALANCE_LIMIT_PCT = 3.0

FAULT_NAMES = {
    0: "None",
    1: "RotorUnbalance",
    2: "Misalignment",
    3: "BearingWear",
    4: "PhaseUnbalance",
}


def iso_zone(rms_mm_s: float, group: str = "group2-rigid") -> str:
    ab, bc, cd = ISO_LIMITS[group]
    if rms_mm_s < ab:
        return "A"
    if rms_mm_s < bc:
        return "B"
    if rms_mm_s < cd:
        return "C"
    return "D"


def phase_unbalance_pct(ia: float, ib: float, ic: float) -> float:
    mean = (ia + ib + ic) / 3.0
    if mean <= 0.0:
        return 0.0
    return 100.0 * max(abs(ia - mean), abs(ib - mean), abs(ic - mean)) / mean


@dataclass(frozen=True)
class FaultAssessment:
    code: int
    name: str
    evidence: float
    scores: dict[str, float]


def classify(
    band_1x: float,
    band_2x: float,
    band_hf: float,
    current_unbalance: float,
    group: str = "group2-rigid",
) -> FaultAssessment:
    """Signature-evidence classifier (see README fault signature matrix)."""
    _, bc, _ = ISO_LIMITS[group]
    scores = {
        "RotorUnbalance": band_1x / (0.80 * bc),
        "Misalignment": band_2x / (0.50 * bc),
        "BearingWear": band_hf / (0.25 * bc),
        "PhaseUnbalance": current_unbalance / NEMA_UNBALANCE_LIMIT_PCT,
    }
    name = max(scores, key=scores.get)
    evidence = scores[name]
    if evidence < 0.85:
        return FaultAssessment(0, "None", evidence, scores)
    code = {v: k for k, v in FAULT_NAMES.items()}[name]
    return FaultAssessment(code, name, evidence, scores)


@dataclass(frozen=True)
class IsoContext:
    group: str
    ab: float
    bc: float
    cd: float
    zone: str


def iso_context(rms_mm_s: float, group: str = "group2-rigid") -> IsoContext:
    ab, bc, cd = ISO_LIMITS[group]
    return IsoContext(group, ab, bc, cd, iso_zone(rms_mm_s, group))


def remaining_useful_life_h(
    ages_h: "np.ndarray | list[float]",
    rms: "np.ndarray | list[float]",
    failure_mm_s: float,
) -> float:
    """Exponential-trend RUL, mirroring the firmware implementation.

    Fits ln(rms) = a + b*age by least squares and returns hours until
    `failure_mm_s`. Stable/improving trends return the firmware's 5-year
    "no degradation detected" value.
    """
    import numpy as np

    ages = np.asarray(ages_h, dtype=float)
    values = np.asarray(rms, dtype=float)
    mask = (values > 0) & np.isfinite(values)
    ages, values = ages[mask], values[mask]
    stable_rul = 43800.0
    if ages.size < 3:
        return stable_rul

    y = np.log(values)
    b, a = np.polyfit(ages, y, 1)
    if b <= 0:
        return stable_rul
    t_fail = (math.log(failure_mm_s) - a) / b
    return float(max(0.0, min(t_fail - ages.max(), 10 * stable_rul)))


ZONE_COLORS = {"A": "#2E9E5B", "B": "#8DBB2E", "C": "#F5A623", "D": "#C0392B"}

ZoneLabel = Literal["A", "B", "C", "D"]
