"""SCADA + predictive-maintenance dashboard for the IIoT edge gateway.

Run:
    streamlit run scada_dashboard/app.py

Data modes
    Live Modbus TCP  - reads registers 40001..40020 from firmware_esp32 (:502)
    Simulated asset  - physics-shaped demo data, clearly labelled in the UI
"""

from __future__ import annotations

import os
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import streamlit as st

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from iso10816 import (  # noqa: E402
    ISO_GROUP_LABELS,
    ISO_LIMITS,
    ZONE_COLORS,
    iso_context,
)
from modbus_source import REGISTER_MAP, Snapshot, make_source  # noqa: E402

st.set_page_config(
    page_title="IIoT Pump Condition Monitoring",
    page_icon="⚙️",
    layout="wide",
)

NAVY = "#10263B"
STEEL = "#23527C"
AMBER = "#F5A623"
RED = "#C0392B"
GREEN = "#2E9E5B"
GREY = "#6B7A8F"

# Synthetic fleet reliability dataset used for the MTBF/MTTR tiles. Replace with
# a historian query in production; labelled as demo data in the UI.
FLEET = {"assets": 12, "window_days": 90, "failures": 2, "mttr_h": 6.5}


def fleet_reliability() -> tuple[float, float]:
    mtbf_h = FLEET["assets"] * FLEET["window_days"] * 24.0 / FLEET["failures"]
    return mtbf_h, FLEET["mttr_h"]


def style_axes(ax: plt.Axes, title: str, xlabel: str, ylabel: str) -> None:
    ax.set_title(title, fontsize=11, fontweight="bold", color=NAVY, loc="left")
    ax.set_xlabel(xlabel, fontsize=9, color=GREY)
    ax.set_ylabel(ylabel, fontsize=9, color=GREY)
    ax.tick_params(labelsize=8, colors=GREY)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color("#C9D2DC")
    ax.grid(alpha=0.25, linewidth=0.6)


def spectrum_figure(snap: Snapshot, group: str) -> plt.Figure:
    limits = ISO_LIMITS[group]
    fig, (ax_t, ax_f) = plt.subplots(
        2, 1, figsize=(9.6, 5.6), gridspec_kw={"height_ratios": [1, 2]}
    )
    if snap.waveform is not None and snap.waveform_t is not None:
        ax_t.plot(snap.waveform_t * 1000.0, snap.waveform, color=STEEL, linewidth=1.0)
        style_axes(ax_t, "Velocity waveform (200 ms window)", "time (ms)", "mm/s")
    else:
        ax_t.text(0.5, 0.5, "waveform not streamed in live mode",
                  ha="center", va="center", color=GREY, transform=ax_t.transAxes)
        ax_t.set_axis_off()

    if snap.spectrum_f is not None and snap.spectrum_a is not None:
        f_max = 500.0
        sel = snap.spectrum_f <= f_max
        f0 = max(snap.values["f_vfd"], 1.0)
        ax_f.plot(snap.spectrum_f[sel], snap.spectrum_a[sel], color=STEEL,
                  linewidth=0.9)
        ax_f.axvspan(4 * f0, 15 * f0, color=AMBER, alpha=0.10,
                     label="bearing band 4x..15x")
        for k, color, label in ((1, NAVY, "1x"), (2, AMBER, "2x")):
            idx = int(np.argmin(np.abs(snap.spectrum_f - k * f0)))
            amp = float(snap.spectrum_a[idx])
            ax_f.plot([k * f0], [amp], "o", color=color, markersize=4)
            ax_f.annotate(f"{label} @ {k * f0:.1f} Hz", (k * f0, amp),
                          xytext=(6, 4), textcoords="offset points",
                          fontsize=8, color=color)
        ax_f.axhline(limits[2], color=RED, linestyle="--", linewidth=0.9,
                     label=f"zone C/D = {limits[2]:.1f} mm/s")
        ax_f.legend(fontsize=8, frameon=False, loc="upper right")
    else:
        ax_f.text(0.5, 0.5, "spectrum not streamed in live mode",
                  ha="center", va="center", color=GREY, transform=ax_f.transAxes)
    style_axes(ax_f, "Velocity spectrum with signature bands", "frequency (Hz)", "mm/s")
    fig.tight_layout()
    return fig


def trend_figure(snap: Snapshot, group: str) -> plt.Figure:
    ab, bc, cd = ISO_LIMITS[group]
    fig, ax = plt.subplots(figsize=(9.6, 3.6))
    if snap.trend_days is not None and snap.trend_rms is not None:
        ax.plot(snap.trend_days, snap.trend_rms, color=NAVY, linewidth=1.6,
                label="RMS velocity")
        x_max = float(snap.trend_days.max()) * 1.45
        ax.set_xlim(0, x_max)
        ax.axhspan(0, ab, color=GREEN, alpha=0.10)
        ax.axhspan(ab, bc, color="#8DBB2E", alpha=0.10)
        ax.axhspan(bc, cd, color=AMBER, alpha=0.14)
        ax.axhspan(cd, max(cd * 1.6, float(snap.trend_rms.max()) * 1.1),
                   color=RED, alpha=0.12)
        for y, label in ((ab, "A/B"), (bc, "B/C"), (cd, "C/D")):
            ax.axhline(y, color=GREY, linestyle=":", linewidth=0.8)
            ax.annotate(label, (0, y), xytext=(2, 2), textcoords="offset points",
                        fontsize=7, color=GREY)
        if snap.rul_hours is not None and snap.rul_hours < 10 * 43800:
            rul_days = snap.rul_hours / 24.0
            ax.annotate(
                f"RUL ≈ {rul_days:.0f} days",
                xy=(float(snap.trend_days.max()), float(snap.trend_rms.max())),
                xytext=(float(snap.trend_days.max()) * 1.05, cd),
                fontsize=9, color=RED,
                arrowprops=dict(arrowstyle="->", color=RED, linewidth=0.9),
            )
        ax.set_ylim(0, max(cd * 1.6, float(snap.trend_rms.max()) * 1.1))
    else:
        ax.text(0.5, 0.5, "trend history is built on the edge node (live mode)",
                ha="center", va="center", color=GREY, transform=ax.transAxes)
    style_axes(ax, "Vibration trend vs ISO 10816-3 zones", "days", "mm/s RMS")
    fig.tight_layout()
    return fig


def register_frame(snap: Snapshot) -> "pd.DataFrame":
    import pandas as pd

    rows = []
    for offset, key, label, unit, scale, access, group in REGISTER_MAP:
        raw = snap.registers[offset] if offset < len(snap.registers) else 0
        value = raw * scale
        shown = f"{value:.2f}" if scale < 1 else f"{value:.0f}"
        rows.append({
            "Address": f"4{offset + 1:04d}",
            "Signal": label,
            "Raw": raw,
            "Value": shown,
            "Unit": unit,
            "Scaling": f"x{scale:g}",
            "Access": access,
            "Group": group,
        })
    return pd.DataFrame(rows)


def zone_badge(zone: str) -> str:
    return f":{'green' if zone in 'AB' else 'orange' if zone == 'C' else 'red'}[Zone {zone}]"


def render_snapshot(snap: Snapshot, group: str) -> None:
    values = snap.values
    mtbf_h, mttr_h = fleet_reliability()
    rul_h = snap.rul_hours
    if rul_h is None:
        rul_h = 43800.0

    if snap.source == "simulated":
        st.warning(
            "Simulated asset data — no gateway is attached. Values are "
            "physics-shaped demo signals; do not use them for maintenance decisions.",
            icon="⚠️",
        )

    c1, c2, c3, c4, c5, c6 = st.columns(6)
    c1.metric("Vibration RMS", f"{values['vib_rms']:.2f} mm/s",
              f"ISO zone {snap.zone}", delta_color="inverse")
    c2.metric("Crest factors", f"{values['vib_crest']:.2f} / {values['i_crest']:.2f}",
              "vibration / current (sine ≈ 1.41)", delta_color="off")
    c3.metric("Current unbalance", f"{values['i_unbalance']:.2f} %",
              f"limit {3.0:.0f} % (NEMA MG-1)", delta_color="inverse")
    c4.metric("Bearing temp", f"{values['t_bearing']:.1f} °C", "alarm > 85 °C",
              delta_color="off")
    c5.metric("Remaining useful life", f"{rul_h / 24.0:.0f} days",
              "trend to zone C/D", delta_color="off")
    c6.metric("MTBF / MTTR", f"{mtbf_h:,.0f} h",
              f"MTTR {mttr_h:.1f} h", delta_color="off")

    st.markdown(
        zone_badge(snap.zone)
        + f"  ·  fault signature: **{snap.fault.name}** "
        f"(evidence {snap.fault.evidence:.2f})  ·  "
        f"Iso group: {ISO_GROUP_LABELS[group]}"
    )

    tab_live, tab_regs, tab_diag = st.tabs(["Live telemetry", "Register map", "Diagnostics"])

    with tab_live:
        st.pyplot(spectrum_figure(snap, group), width="stretch")
        st.pyplot(trend_figure(snap, group), width="stretch")

    with tab_regs:
        st.dataframe(register_frame(snap), width="stretch", hide_index=True,
                     height=720)
        st.caption(
            "Holding registers 40001–40010 mirror the RS-485 slave; 40011–40020 "
            "are computed by the ESP32-S3 edge node."
        )

    with tab_diag:
        st.subheader("Fault signature matrix")
        scores = snap.fault.scores
        thresholds = {
            "RotorUnbalance": "1x ≥ 0.80 × B/C",
            "Misalignment": "2x ≥ 0.50 × B/C",
            "BearingWear": "HF (4x–15x) ≥ 0.25 × B/C",
            "PhaseUnbalance": "I-unbalance ≥ 3 %",
        }
        for name, score in sorted(scores.items(), key=lambda kv: -kv[1]):
            st.progress(min(score / 2.0, 1.0), text=f"{name}: {score:.2f} "
                                                    f"(threshold {thresholds[name]})")
        ctx = iso_context(values["vib_rms"], group)
        st.caption(
            f"ISO 10816-3 {ISO_GROUP_LABELS[group]}: A/B {ctx.ab} · B/C {ctx.bc} "
            f"· C/D {ctx.cd} mm/s — current zone {ctx.zone}. "
            "Evidence ≥ 0.85 raises the fault; RUL is an exponential-trend "
            "estimate, not a certified prognosis."
        )
        st.subheader("Reliability (demo fleet dataset)")
        st.caption(
            f"{FLEET['assets']} assets over {FLEET['window_days']} days with "
            f"{FLEET['failures']} failures. Replace with historian query in production."
        )


def main() -> None:
    st.markdown(
        f"<h2 style='color:{NAVY};margin-bottom:0'>Industrial IIoT gateway · "
        "pump condition monitoring</h2>",
        unsafe_allow_html=True,
    )
    st.caption(
        "ESP32-S3 + W5500 + MAX485 edge node → Modbus TCP / MQTT → ISO 10816-3 "
        "severity, fault signatures and remaining useful life."
    )

    with st.sidebar:
        st.header("Data source")
        mode = st.radio("Mode", ["Simulated asset", "Live Modbus TCP"], index=0)
        host = st.text_input("Gateway IP", "10.20.0.42", disabled=mode != "Live Modbus TCP")
        port = st.number_input("Modbus TCP port", 1, 65535, 502, disabled=mode != "Live Modbus TCP")
        slave = st.number_input("Slave / unit id", 1, 247, 1, disabled=mode != "Live Modbus TCP")
        group = st.selectbox("ISO 10816-3 evaluation group",
                             list(ISO_GROUP_LABELS), index=0,
                             format_func=lambda k: ISO_GROUP_LABELS[k])
        refresh = st.slider("Refresh interval (s)", 2, 60, 5)
        st.divider()
        st.caption("Thresholds: ISO 10816-3:1998 Table 2 · Current unbalance "
                   "limit: NEMA MG-1.")

    source = make_source(mode, host, int(port), int(slave), group)

    @st.fragment(run_every=refresh)
    def panel() -> None:
        try:
            snap = source.read()
        except Exception as exc:  # noqa: BLE001 - surface link errors to the operator
            st.error(f"Gateway unreachable: {exc}. Showing simulated data instead.")
            snap = make_source("Simulated asset", host, int(port), int(slave), group).read()
            snap.source = "simulated"
        render_snapshot(snap, group)

    panel()


if __name__ == "__main__":
    main()
