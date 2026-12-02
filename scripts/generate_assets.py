#!/usr/bin/env python3
"""Generate the three README figures for the IIoT gateway project.

Outputs (300 dpi, PNG, under assets/):
    assets/iiot_gateway_architecture.png      end-to-end retro-fit architecture
    assets/modbus_frame_and_register_map.png   RTU/TCP framing + 20-register image
    assets/predictive_maintenance_trends.png   diagnostics & RUL story

Run:  python scripts/generate_assets.py
Requires: matplotlib, numpy (see requirements.txt). Deterministic (seed 7).
"""

from __future__ import annotations

import math
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import Circle, FancyArrowPatch, FancyBboxPatch

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSETS = os.path.join(ROOT, "assets")
DPI = 300

NAVY = "#10263B"
STEEL = "#23527C"
STEEL_LIGHT = "#3C6E9F"
AMBER = "#F5A623"
AMBER_DEEP = "#B45309"
RED = "#C0392B"
GREEN = "#2E9E5B"
GREY = "#6B7A8F"
LIGHT = "#EEF3F8"
LINE = "#C9D2DC"

plt.rcParams.update({
    "font.family": "DejaVu Sans",
    "font.size": 8,
    "axes.edgecolor": LINE,
    "axes.labelcolor": GREY,
    "xtick.color": GREY,
    "ytick.color": GREY,
    "savefig.facecolor": "white",
    "figure.facecolor": "white",
})


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------
def rounded(ax, x, y, w, h, face, edge, lw=1.0, radius=1.0, alpha=1.0, z=2):
    ax.add_patch(FancyBboxPatch(
        (x, y), w, h,
        boxstyle=f"round,pad=0.2,rounding_size={radius}",
        linewidth=lw, edgecolor=edge, facecolor=face, alpha=alpha, zorder=z,
    ))


def label(ax, x, y, text, size=8, color=NAVY, weight="normal", ha="left",
          va="center", z=5, style="normal", rotation=0, family="DejaVu Sans"):
    return ax.text(x, y, text, fontsize=size, color=color, fontweight=weight,
                   ha=ha, va=va, zorder=z, style=style, rotation=rotation,
                   family=family)


def arrow(ax, p0, p1, color=GREY, lw=1.4, ms=10, ls="-", z=4, rad=0.0):
    ax.add_patch(FancyArrowPatch(
        p0, p1, arrowstyle="-|>", mutation_scale=ms, color=color, linewidth=lw,
        linestyle=ls, zorder=z, shrinkA=0, shrinkB=0,
        connectionstyle=f"arc3,rad={rad}",
    ))


def device_box(ax, x, y, w, h, title, lines, face="#FFFFFF", edge=STEEL,
               title_size=8.2, body_size=6.9, step=3.0):
    rounded(ax, x, y, w, h, face, edge)
    label(ax, x + 1.6, y + h - 2.7, title, size=title_size, weight="bold")
    for i, line in enumerate(lines):
        label(ax, x + 1.6, y + h - 5.6 - i * step, line, size=body_size,
              color="#3C4A5A")


def layer(ax, x, w, title, edge, tint, y=6, h=74):
    rounded(ax, x, y, w, h, tint, edge, lw=0.9, radius=1.5)
    label(ax, x + w / 2.0, y + h + 3.2, title, size=9.0, weight="bold", color=edge,
          ha="center")


def save(fig, name):
    path = os.path.join(ASSETS, name)
    fig.savefig(path, dpi=DPI, bbox_inches="tight", pad_inches=0.18,
                facecolor="white")
    plt.close(fig)
    print(f"wrote {os.path.relpath(path, ROOT)} ({os.path.getsize(path) / 1024:.0f} KiB)")


# ---------------------------------------------------------------------------
# Figure 1 - system architecture
# ---------------------------------------------------------------------------
def figure_architecture():
    fig, ax = plt.subplots(figsize=(13.2, 7.2))
    ax.set_xlim(0, 160)
    ax.set_ylim(3, 87)
    ax.set_axis_off()

    layer(ax, 2, 34, "FIELD LEVEL", STEEL, "#F6F9FC")
    layer(ax, 50, 50, "EDGE LEVEL", AMBER_DEEP, "#FFFBF2")
    layer(ax, 106, 52, "PLANT NETWORK · CLOUD", GREEN, "#F6FBF7")

    # --- field level -------------------------------------------------------
    device_box(ax, 4, 62, 29, 14, "Variable-frequency drive",
               ["Modbus RTU slave, 8N1", "Exposes 40001–40010", "4–20 mA / PT100 I/O"],
               title_size=7.5)
    arrow(ax, (18, 62), (18, 57.2), color=STEEL_LIGHT)

    ax.add_patch(Circle((18, 50), 6.5, facecolor="#FFFFFF", edgecolor=STEEL,
                        linewidth=1.4, zorder=3))
    label(ax, 18, 51.2, "M", size=14, weight="bold", ha="center")
    label(ax, 18, 46.6, "3~", size=9.0, color=STEEL, ha="center")
    label(ax, 18, 40.2, "37 kW pump motor", size=7.2, color=GREY, ha="center")

    device_box(ax, 5, 13, 26, 22, "Condition retrofit kit",
               ["Piezo accelerometer", "10 mV per mm/s velocity",
                "CT burden 0–3.3 V (crest)", "PT100 bearing RTD",
                "2 kHz sample window"])

    # RS-485 bus: two conductors from VFD to the MAX485 transceiver
    for y in (68.0, 65.4):
        ax.plot([31.2, 56.0], [y, y], color=NAVY, lw=1.5, zorder=3)
    arrow(ax, (49.0, 65.4), (55.6, 65.4), color=NAVY, lw=1.1, ms=8)
    label(ax, 36.9, 61.4, "RS-485 A/B · 120 Ω", size=5.2, color=NAVY)
    label(ax, 36.9, 58.4, "RTU 8N1 · poll 250 ms", size=5.2, color=GREY)

    # Analog vibration path kit -> ESP32 ADC (polyline through the gap)
    ax.plot([31.2, 40.0], [18.0, 18.0], color=STEEL_LIGHT, lw=1.2, zorder=3)
    ax.plot([40.0, 40.0], [18.0, 46.5], color=STEEL_LIGHT, lw=1.2, zorder=3)
    arrow(ax, (40.0, 46.5), (55.8, 46.5), color=STEEL_LIGHT, lw=1.2, ms=8)
    label(ax, 41.6, 32.0, "0–3.3 V · 2 kHz", size=5.6, color=STEEL_LIGHT,
          rotation=90, ha="center")

    # --- edge level --------------------------------------------------------
    rounded(ax, 52, 8, 46, 70, "#FFFDF8", AMBER_DEEP, lw=1.4, radius=1.4)
    label(ax, 54.5, 74.5, "ESP32-S3 edge gateway", size=9.2, weight="bold")
    label(ax, 54.5, 71.2, "timer-driven loop, no blocking ISRs", size=6.2,
          color=GREY, style="italic")

    device_box(ax, 56, 56, 40, 12, "MAX485 half-duplex transceiver",
               ["DE/RE on GPIO4 · UART1 RX/TX", "frame turnaround by ModbusRTU stack"],
               title_size=7.7, body_size=6.6)
    device_box(ax, 56, 38, 40, 13, "ESP32-S3 · 240 MHz · 8 MB PSRAM",
               ["RTU master → 20-register image", "RMS · crest · Goertzel 1x/2x/HF",
                "ISO 10816-3 zone · signature · RUL"], title_size=7.7, body_size=6.6)
    device_box(ax, 56, 19, 40, 12, "W5500 · 10/100 Ethernet over SPI",
               ["Hard-wired TCP/IP offload", "Modbus TCP server :502"],
               title_size=7.7, body_size=6.6)

    arrow(ax, (76, 56), (76, 51.6), color=STEEL, lw=1.3, ms=9)
    arrow(ax, (76, 38), (76, 31.6), color=STEEL, lw=1.3, ms=9)
    label(ax, 77.2, 53.8, "UART", size=6.0, color=GREY)
    label(ax, 77.2, 34.8, "SPI", size=6.0, color=GREY)

    # --- plant / cloud -----------------------------------------------------
    device_box(ax, 109, 58, 46, 16, "SCADA · Modbus TCP poller",
               ["Reads 40001–40020 every 1 s", "Streamlit operator dashboard",
                "Alarm banner: warn / trip / fault"], edge=GREEN, title_size=8.0)
    device_box(ax, 109, 36, 46, 16, "Historian · MQTT ingestion",
               ["plant/line1/pump01/telemetry", "5 s JSON cadence, keep-alive 30 s",
                "Per-hour trend ring buffer"], edge=GREEN, title_size=8.0)
    device_box(ax, 109, 12, 46, 16, "Predictive analytics · CMMS",
               ["ISO 10816-3 zone + signatures", "Exponential RUL estimate",
                "Work order before zone D"], edge=GREEN, title_size=8.0)

    # Ethernet trunk: one uplink, three consumers
    ax.plot([96.2, 102.6], [25, 25], color=GREEN, lw=1.5, zorder=3)
    ax.plot([102.6, 102.6], [20, 66], color=GREEN, lw=1.5, zorder=3)
    for y in (66, 44, 20):
        arrow(ax, (102.6, y), (108.6, y), color=GREEN, lw=1.5, ms=9)
    label(ax, 58.0, 14.6, "100BASE-TX uplink → OT VLAN 10.20.0.0/24", size=5.4,
          color=GREEN, weight="bold")
    label(ax, 110.0, 76.6, "Modbus TCP :502", size=5.4, color=GREEN)
    label(ax, 110.0, 54.6, "MQTT JSON 5 s", size=5.4, color=GREEN)
    label(ax, 110.0, 30.6, "RUL + work orders", size=5.4, color=GREEN)

    fig.text(0.5, 1.02,
             "Industrial IIoT retro-fit: RS-485 Modbus gateway with on-edge condition monitoring",
             ha="center", va="top", fontsize=13, fontweight="bold", color=NAVY)
    fig.text(0.5, -0.015,
             "Figure 1 — No plant shutdown: the kit taps the VFD's RS-485 bus and a motor-mounted accelerometer, "
             "then serves Modbus TCP and publishes MQTT JSON.",
             ha="center", va="top", fontsize=7.6, color=GREY)
    save(fig, "iiot_gateway_architecture.png")


# ---------------------------------------------------------------------------
# Figure 2 - Modbus framing and the 20-register image
# ---------------------------------------------------------------------------
def frame_row(ax, x, y, cells, height=6.5):
    cx = x
    for title, subtitle, w in cells:
        rounded(ax, cx, y, w, height, "#FFFFFF", STEEL, lw=1.2, radius=0.7)
        label(ax, cx + w / 2, y + height / 2 + 1.0, title, size=7.4, weight="bold",
              ha="center")
        label(ax, cx + w / 2, y + height / 2 - 1.5, subtitle, size=6.0, color=GREY,
              ha="center")
        cx += w
    return cx


def figure_register_map():
    fig = plt.figure(figsize=(13.2, 8.6))

    ax1 = fig.add_axes([0.04, 0.705, 0.42, 0.225])
    ax2 = fig.add_axes([0.535, 0.705, 0.42, 0.225])
    for a in (ax1, ax2):
        a.set_xlim(0, 100)
        a.set_ylim(0, 29)
        a.set_axis_off()

    # --- RTU ADU -----------------------------------------------------------
    label(ax1, 0, 27.2, "Modbus RTU ADU — serial, RS-485", size=9.0, weight="bold")
    label(ax1, 0, 24.2, "3.5-character idle gaps frame each request; CRC-16/Modbus checks it",
          size=6.2, color=GREY)
    frame_row(ax1, 1, 12.5, [
        ("Slave", "1 byte", 13),
        ("Func 03", "1 byte", 13),
        ("Start addr", "2 bytes", 17),
        ("Quantity", "2 bytes", 16),
        ("CRC-16", "2 B, low first", 19),
    ])
    label(ax1, 1, 9.2, "req   01 03 00 00 00 0A — —", size=6.2, color=STEEL,
          family="DejaVu Sans Mono")
    label(ax1, 1, 6.4, "resp  01 03 14 <10 regs, big-endian> — —", size=6.2,
          color=STEEL, family="DejaVu Sans Mono")
    label(ax1, 1, 3.2, "response timeout 500 ms · DE/RE turnaround by MAX485",
          size=6.0, color=GREY)

    # --- TCP ADU -----------------------------------------------------------
    label(ax2, 0, 27.2, "Modbus TCP ADU — Ethernet, port 502", size=9.0, weight="bold")
    label(ax2, 0, 24.2, "7-byte MBAP header + PDU; TCP provides framing, so no CRC",
          size=6.2, color=GREY)
    frame_row(ax2, 1, 12.5, [
        ("Tx ID", "2 B", 12),
        ("Proto", "00 00", 13),
        ("Length", "2 B", 12),
        ("Unit", "1 B", 10),
        ("Func", "1 B", 11),
        ("Data", "2..252 B", 22),
    ])
    label(ax2, 1, 9.2, "Length counts Unit + PDU · Tx ID pairs request and response",
          size=6.2, color=GREY)
    label(ax2, 1, 6.4, "W5500 answers SCADA in well under 5 ms (hardware TCP/IP stack)",
          size=6.2, color=GREY)
    label(ax2, 1, 3.2, "One TCP connection can pipeline several transactions",
          size=6.0, color=GREY)

    # --- register table ----------------------------------------------------
    rows = [
        ("40001", "Line voltage L1", "V", "×0.1", "slave", "E"),
        ("40002", "Line voltage L2", "V", "×0.1", "slave", "E"),
        ("40003", "Line voltage L3", "V", "×0.1", "slave", "E"),
        ("40004", "Motor current L1", "A", "×0.01", "slave", "E"),
        ("40005", "Motor current L2", "A", "×0.01", "slave", "E"),
        ("40006", "Motor current L3", "A", "×0.01", "slave", "E"),
        ("40007", "VFD output frequency", "Hz", "×0.01", "slave", "D"),
        ("40008", "Motor speed", "rpm", "×1", "slave", "D"),
        ("40009", "Bearing temperature", "°C", "×0.1", "slave", "T"),
        ("40010", "Winding temperature", "°C", "×0.1", "slave", "T"),
        ("40011", "Vibration RMS velocity", "mm/s", "×0.01", "edge", "C"),
        ("40012", "Vibration crest factor", "—", "×0.01", "edge", "C"),
        ("40013", "Motor current crest factor", "—", "×0.01", "edge", "C"),
        ("40014", "1x band amplitude", "mm/s", "×0.01", "edge", "C"),
        ("40015", "2x band amplitude", "mm/s", "×0.01", "edge", "C"),
        ("40016", "Bearing band, 4x..15x", "mm/s", "×0.01", "edge", "C"),
        ("40017", "Current unbalance", "%", "×0.01", "edge", "C"),
        ("40018", "ISO 10816-3 zone, 0=A..3=D", "code", "×1", "edge", "S"),
        ("40019", "Fault class, 0..4", "code", "×1", "edge", "S"),
        ("40020", "Alarm bitmap warn/trip/fault", "bits", "×1", "edge", "S"),
    ]
    group_fill = {"E": "#E8F0F8", "D": "#F3F0E6", "T": "#FBEDE8",
                  "C": "#EAF5EE", "S": "#F2F0F7"}

    ax3 = fig.add_axes([0.04, 0.055, 0.92, 0.555])
    ax3.set_axis_off()
    table = ax3.table(
        cellText=[[r[0], r[1], r[2], r[3], r[4]] for r in rows],
        colLabels=["Address", "Signal (holding register)", "Unit", "Scaling", "Source"],
        cellColours=[[group_fill[r[5]]] * 5 for r in rows],
        colWidths=[0.10, 0.565, 0.065, 0.10, 0.10],
        cellLoc="left",
        bbox=[0.0, 0.0, 1.0, 1.0],
    )
    table.auto_set_font_size(False)
    table.set_fontsize(7.4)
    for (row, col), cell in table.get_celld().items():
        cell.set_edgecolor("white")
        cell.set_linewidth(1.2)
        if row == 0:
            cell.set_facecolor(NAVY)
            cell.set_text_props(color="white", fontweight="bold")
        else:
            cell.set_text_props(color="#22303F")
            cell.PAD = 0.05

    fig.text(0.04, 0.655,
             "Gateway register image — 20 holding registers, 2-decimal fixed point",
             fontsize=9.0, fontweight="bold", color=NAVY, va="bottom")
    fig.text(0.04, 0.63,
             "40001–40010 mirrored from the RS-485 slave · 40011–40020 computed on the edge node",
             fontsize=6.6, color=GREY, va="bottom")
    fig.text(0.5, 1.015, "Modbus framing and gateway register map",
             ha="center", va="top", fontsize=13, fontweight="bold", color=NAVY)
    fig.text(0.5, 0.005,
             "Figure 2 — The register image is the single contract shared by the Modbus TCP server, "
             "the MQTT payload and the SCADA dashboard.",
             ha="center", va="bottom", fontsize=7.6, color=GREY)
    save(fig, "modbus_frame_and_register_map.png")


# ---------------------------------------------------------------------------
# Figure 3 - predictive maintenance analysis
# ---------------------------------------------------------------------------
def figure_trends():
    rng = np.random.default_rng(7)
    fs, f0, n = 2000.0, 29.4, 4096
    t = np.arange(n) / fs

    healthy = (
        0.9 * math.sqrt(2) * np.sin(2 * math.pi * f0 * t)
        + 0.25 * math.sqrt(2) * np.sin(2 * math.pi * 2 * f0 * t + 0.4)
        + 0.12 * math.sqrt(2) * np.sin(2 * math.pi * 8 * f0 * t + 1.1)
        + rng.normal(0, 0.03, n)
    )
    degrading = (
        3.6 * math.sqrt(2) * np.sin(2 * math.pi * f0 * t)
        + 1.1 * math.sqrt(2) * np.sin(2 * math.pi * 2 * f0 * t + 0.4)
        + 0.95 * math.sqrt(2) * np.sin(2 * math.pi * 8 * f0 * t + 1.1)
        + rng.normal(0, 0.06, n)
    )
    rms_h = float(np.sqrt(np.mean(healthy ** 2)))
    rms_d = float(np.sqrt(np.mean(degrading ** 2)))

    fig, axes = plt.subplots(2, 2, figsize=(13.2, 8.2))
    ax_t, ax_f, ax_trend, ax_score = axes.ravel()
    for ax in axes.ravel():
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)
        ax.grid(alpha=0.22, linewidth=0.6)
        ax.tick_params(labelsize=7.2)

    # (a) waveform ----------------------------------------------------------
    m = int(0.2 * fs)
    ax_t.plot(t[:m] * 1000, healthy[:m], color=STEEL, lw=1.0,
              label=f"healthy ({rms_h:.1f} mm/s RMS)")
    ax_t.plot(t[:m] * 1000, degrading[:m], color=AMBER_DEEP, lw=1.0,
              label=f"degrading ({rms_d:.1f} mm/s RMS)")
    ax_t.set_title("(a) Velocity waveform, 200 ms window", loc="left", fontsize=9.4,
                   fontweight="bold", color=NAVY)
    ax_t.set_xlabel("time (ms)", fontsize=8)
    ax_t.set_ylabel("mm/s", fontsize=8)
    ax_t.legend(fontsize=7, frameon=False, loc="upper right")

    # (b) spectrum ----------------------------------------------------------
    freqs = np.fft.rfftfreq(n, 1 / fs)
    sel = freqs <= 500
    spectra = {}
    for sig, color, name in ((healthy, STEEL, "healthy"),
                             (degrading, AMBER_DEEP, "degrading")):
        amp = 2 * np.abs(np.fft.rfft(sig)) / n
        spectra[name] = amp
        ax_f.semilogy(freqs[sel], amp[sel], color=color, lw=0.9, label=name)
    ax_f.axvspan(4 * f0, 15 * f0, color=AMBER, alpha=0.13)
    ax_f.text(4.4 * f0, 0.30, "bearing band 4x..15x", fontsize=6.4, color="#8A4B00",
              va="center")
    for k, name in ((1, "1x"), (2, "2x")):
        idx = int(np.argmin(np.abs(freqs - k * f0)))
        y = float(spectra["degrading"][idx])
        ax_f.annotate(name, (k * f0, y), xytext=(4, 3), textcoords="offset points",
                      fontsize=7, color=NAVY, fontweight="bold")
    ax_f.set_title("(b) Velocity spectrum — 1x growth flags rotor unbalance",
                   loc="left", fontsize=9.4, fontweight="bold", color=NAVY)
    ax_f.set_xlabel("frequency (Hz)", fontsize=8)
    ax_f.set_ylabel("amplitude (mm/s, log)", fontsize=8)
    ax_f.legend(fontsize=7, frameon=False, loc="upper right")

    # (c) trend + RUL -------------------------------------------------------
    days = np.arange(0, 181)
    rms = 1.15 * np.exp(0.00685 * days) + rng.normal(0, 0.025, days.size)
    ab, bc, cd = 1.4, 2.8, 4.5  # ISO 10816-3, group 2, rigid mounting
    ax_trend.fill_between([0, 220], 0, ab, color=GREEN, alpha=0.10)
    ax_trend.fill_between([0, 220], ab, bc, color="#8DBB2E", alpha=0.12)
    ax_trend.fill_between([0, 220], bc, cd, color=AMBER, alpha=0.16)
    ax_trend.fill_between([0, 220], cd, 8.0, color=RED, alpha=0.12)
    ax_trend.plot(days, rms, color=NAVY, lw=1.6, label="measured RMS")
    for y, name in ((ab, "A/B"), (bc, "B/C"), (cd, "C/D")):
        ax_trend.axhline(y, color=GREY, ls=":", lw=0.8)
        ax_trend.annotate(name, (1, y), xytext=(1, 2), textcoords="offset points",
                          fontsize=6.4, color=GREY)

    b, a = np.polyfit(days, np.log(rms), 1)
    t_fail = (math.log(cd) - a) / b
    proj_days = np.linspace(days.max(), min(t_fail, 220), 30)
    ax_trend.plot(proj_days, np.exp(a + b * proj_days), color=RED, ls="--", lw=1.3,
                  label="exponential projection")
    ax_trend.axvline(t_fail, color=RED, lw=0.9, ls="-.")
    ax_trend.annotate(
        f"RUL ≈ {t_fail - days.max():.0f} days\nzone C/D at {cd:.1f} mm/s",
        xy=(t_fail, cd), xytext=(max(t_fail - 88, 62), 6.6), fontsize=7.6,
        color=RED, arrowprops=dict(arrowstyle="->", color=RED, lw=0.9),
    )
    ax_trend.set_xlim(0, 220)
    ax_trend.set_ylim(0, 7.6)
    ax_trend.set_title("(c) 180-day trend and remaining useful life", loc="left",
                       fontsize=9.4, fontweight="bold", color=NAVY)
    ax_trend.set_xlabel("days in operation", fontsize=8)
    ax_trend.set_ylabel("RMS velocity (mm/s)", fontsize=8)
    ax_trend.legend(fontsize=7, frameon=False, loc="upper left")

    # (d) signature evidence ------------------------------------------------
    labels = ["1x\nunbalance", "2x\nmisalignment", "HF band\nbearing", "I-unbal\nNEMA"]
    healthy_scores = [0.40, 0.25, 0.34, 0.29]
    degrading_scores = [1.52, 0.78, 1.44, 1.10]
    ypos = np.arange(len(labels))
    ax_score.barh(ypos - 0.19, healthy_scores, height=0.36, color=STEEL, alpha=0.85,
                  label="healthy")
    ax_score.barh(ypos + 0.19, degrading_scores, height=0.36, color=AMBER_DEEP,
                  label="degrading")
    ax_score.axvline(1.0, color=RED, ls="--", lw=1.0)
    ax_score.text(1.055, 1.5, "fault threshold", rotation=90, va="center",
                  fontsize=6.4, color=RED)
    ax_score.set_yticks(ypos)
    ax_score.set_yticklabels(labels, fontsize=7)
    ax_score.invert_yaxis()
    ax_score.set_xlim(0, 1.8)
    ax_score.set_title("(d) Signature evidence — which fault dominates?", loc="left",
                       fontsize=9.4, fontweight="bold", color=NAVY)
    ax_score.set_xlabel("evidence (1.0 = signature threshold)", fontsize=8)
    ax_score.legend(fontsize=7, frameon=False, loc="lower right")

    fig.suptitle("Predictive maintenance: from spectrum to a maintenance date",
                 fontsize=13, fontweight="bold", color=NAVY, y=1.01)
    fig.text(0.5, -0.008,
             "Figure 3 — Representative 37 kW pump. Zones: ISO 10816-3 Table 2 (group 2, rigid). "
             "Current-unbalance limit: NEMA MG-1. RUL is an exponential trend estimate — confirm "
             "with a baseline survey before scheduling work.",
             ha="center", va="top", fontsize=7.6, color=GREY)
    fig.tight_layout(rect=(0, 0.02, 1, 0.99))
    save(fig, "predictive_maintenance_trends.png")


def main():
    os.makedirs(ASSETS, exist_ok=True)
    figure_architecture()
    figure_register_map()
    figure_trends()


if __name__ == "__main__":
    main()
