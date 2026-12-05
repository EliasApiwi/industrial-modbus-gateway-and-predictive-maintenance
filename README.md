[![CI](https://github.com/iliasskjaja/industrial-modbus-gateway-and-predictive-maintenance/actions/workflows/ci.yml/badge.svg)](https://github.com/iliasskjaja/industrial-modbus-gateway-and-predictive-maintenance/actions/workflows/ci.yml)

# Industrial IIoT Modbus Gateway & Predictive Maintenance

An industrial-grade retro-fit kit for condition monitoring of rotating machinery
(pumps, compressors, fans). An **ESP32-S3** edge node polls a VFD over
**Modbus RTU** on a half-duplex RS-485 bus, samples a vibration accelerometer
and a CT burden for waveform-level diagnostics, computes ISO 10816-3 severity
plus RMS and crest-factor metrics, and serves everything as a **Modbus TCP**
server (port 502) and **MQTT JSON** to a historian and a Streamlit dashboard.

![System architecture](assets/iiot_gateway_architecture.png)

![Modbus framing and register map](assets/modbus_frame_and_register_map.png)

![Predictive maintenance diagnostics](assets/predictive_maintenance_trends.png)

---

## Why Industrial Plants Need Edge Retrofitting

Most brownfield plants run critical rotating equipment on drives and starters
that predate Ethernet, with decades of vibration data locked inside a walk-around
analyser and no continuous baseline. The economics are brutal:

- A single unplanned pump failure costs a production line hours of downtime at
  several thousand dollars per hour, plus emergency freight and labour.
- Vibration Analysis (Cat II) routes visit each machine monthly at best; a
  bearing that degrades in two weeks is missed entirely.
- Replacing a VFD/switchboard to get data costs six figures per line and needs a
  shutdown; patching firmware into the PLC is unsafe and slow.

Edge retrofitting inserts a $150–$300 node on the existing RS-485 pair, mounts
one sensor on the bearing housing and starts streaming ISO-aligned indicators
in a day. The gateway must be safe (read-only on the drive bus), autonomous
(store-and-forward, local RUL estimate), protocol-correct (Modbus RTU ↔ Modbus
TCP, MQTT) and honest about what it can and cannot diagnose. This project is
that node, with the numerics testable on a host before anything touches a plant.

## Architecture at a glance

| Level | Hardware | Role |
| --- | --- | --- |
| Field | VFD (Modbus RTU slave), 37 kW motor, accelerometer, CT, PT100 | Process values and raw vibration/current |
| Edge | ESP32-S3 (240 MHz, 8 MB PSRAM) + MAX485 + W5500 | Protocol bridge, DSP, condition monitoring |
| Plant | SCADA, historian, CMMS/analytics | Polling, storage, work orders |

Data flow: Modbus RTU frames → 20-register image → derived metrics written back
into the same image → Modbus TCP reads by SCADA and MQTT publish every 5 s.

### Bill of materials

| # | Part | Qty | Approx. cost | Role |
| --- | --- | --- | --- | --- |
| 1 | ESP32-S3-DevKitC-1 (N16R8) | 1 | $12 | Edge compute: DSP, Modbus, MQTT |
| 2 | W5500 SPI Ethernet module | 1 | $6 | Deterministic 10/100 link, hardware TCP/IP |
| 3 | MAX485 / SP3485 breakout | 1 | $2 | RS-485 half-duplex transceiver |
| 4 | Piezo accelerometer + charge amp (10 mV per mm/s) | 1 | $60–$120 | Vibration velocity window |
| 5 | Split-core CT + 0–3.3 V burden | 1 | $15 | Current waveform, crest factor |
| 6 | PT100 + MAX31865 or smart RTD transmitter | 1 | $10 | Bearing temperature |
| 7 | DIN-rail enclosure, terminals, 120 Ω terminators, TVS, 24 V PSU | 1 set | $40 | Installation hardware |
| 8 | Inverter/energy meter exposing 40001–40010 (existing) | 1 | — | V, I, frequency, temperatures |

Total new hardware: roughly **$150–$300 per machine** depending on sensor class.

## Register map

All holding registers are 2-decimal fixed point unless noted, big-endian, and
readable over Modbus TCP unit 1.

| Address | Signal | Unit | Scaling |
| --- | --- | --- | --- |
| 40001–40003 | Line voltages L1–L3 | V | ×0.1 |
| 40004–40006 | Motor currents L1–L3 | A | ×0.01 |
| 40007 | VFD output frequency | Hz | ×0.01 |
| 40008 | Motor speed | rpm | ×1 |
| 40009 | Bearing temperature | °C | ×0.1 |
| 40010 | Winding temperature | °C | ×0.1 |
| 40011 | Vibration RMS velocity | mm/s | ×0.01 |
| 40012 | Vibration crest factor | — | ×0.01 |
| 40013 | Motor current crest factor | — | ×0.01 |
| 40014 | 1× band amplitude | mm/s | ×0.01 |
| 40015 | 2× band amplitude | mm/s | ×0.01 |
| 40016 | Bearing band 4×..15× | mm/s | ×0.01 |
| 40017 | Current unbalance (NEMA MG-1) | % | ×0.01 |
| 40018 | ISO 10816-3 zone | 0=A .. 3=D | ×1 |
| 40019 | Fault class | 0..4 | ×1 |
| 40020 | Alarm bitmap | bit0 warn, bit1 trip, bit2 fault | ×1 |

40001–40010 mirror the RS-485 slave; 40011–40020 are written by the edge node.
Firmware, MQTT payload and dashboard all decode this one image, so there is a
single contract across the system.

## Firmware

### Quickstart

```bash
# 1. host logic: no hardware, no SDK
make -C firmware_esp32 test        # -> 50 checks, 0 failures

# 2. target build and flash (PlatformIO)
cd firmware_esp32
pio run -e esp32s3-w5500
pio run -e esp32s3-w5500 -t upload
pio device monitor -b 115200
```

`src/core` is portable C++17: Arduino, the ESP32 SDK, Modbus libraries and
Ethernet live only in `src/main.cpp`, so DSP, ISO zones, signature scoring, RUL
and JSON encoding are all covered by host tests. No MCU registers are poked
directly; W5500/MAX485/UART behaviour comes from the Arduino Ethernet,
modbus-esp8266 and Arduino-ESP32 libraries.

### Wiring (ESP32-S3-DevKitC-1)

| Signal | GPIO | Notes |
| --- | --- | --- |
| RS-485 DI (MAX485 → UART TX) | 6 | UART1 TX |
| RS-485 RO (MAX485 → UART RX) | 5 | UART1 RX |
| RS-485 DE + /RE | 4 | Driven by modbus-esp8266 around each frame |
| W5500 SCK / MISO / MOSI / CS / RST | 12 / 13 / 11 / 10 / 14 | SPI (FSPI bank) |
| Accelerometer (charge amp output) | 1 | ADC1_CH0, 0–3.3 V, 10 mV per mm/s |
| CT burden (current waveform) | 2 | ADC1_CH1, 0–3.3 V, 15 A/V |

RS-485: 120 Ω termination at both ends, A/B twisted pair, 115 200 8N1.
Ethernet: static `10.20.0.42/24`, gateway `10.20.0.1`, Modbus TCP on :502.

### Edge loop timing

| Task | Period | Note |
| --- | --- | --- |
| RS-485 poll (10 registers) | 250 ms | Non-blocking ModbusRTU task, 500 ms timeout |
| Analog window (vibration + CT) | 5 s | 0.512 s paced acquisition, then DSP |
| Modbus TCP serve | event | Handled by `mbTcp.task()` |
| MQTT publish | 5 s | Keep-alive 30 s, 768-byte JSON buffer |

Acquisition uses a paced busy-wait for a dependency-free reference
implementation; a production build should stream ADC/I2S-DMA into a ring buffer.
DSP runs in the main loop, never in an ISR, and all payload builders use
fixed-size, heap-free buffers.

### Memory footprint

Static RAM: ~8.2 KB for the two 1024-sample float windows, ~1.7 KB for the
72-point hourly trend, 40 B register image. No dynamic allocation at runtime
beyond the Modbus library's per-frame buffers. App flash size depends on the
ESP32 Arduino core; `pio run` prints the `size` report — budget a 1.5 MB OTA app
partition on 4 MB flash or a 3 MB partition on the 8 MB board.

*Needs on-device verification:* W5500 link bring-up, MAX485 turnaround at
115 200 baud, ADC anti-alias response, and both calibration constants
(`SENSOR_MM_S_PER_V`, `CURRENT_A_PER_V`) against a vibration calibrator and a
clamp meter. None of this is claimed as tested here.

## SCADA dashboard

```bash
pip install -r requirements.txt
streamlit run scada_dashboard/app.py
```

Sidebar: data source (`Live Modbus TCP` or `Simulated asset`), gateway IP/port/
unit id, ISO evaluation group and refresh interval.

- **Live Modbus TCP** reads the 20-register image from the edge node (pymodbus,
  1 s timeout, unit id configurable).
- **Simulated asset** generates physics-shaped demo data (waveform, spectrum and
  trend are mutually consistent). It is always labelled as simulated and must
  not be used for maintenance decisions.

KPIs: vibration RMS with ISO zone, vibration/current crest factors, current
unbalance, bearing temperature, RUL and MTBF/MTTR. Tabs cover the waveform +
spectrum with 1×/2× and bearing-band markers, the full register map, and the
signature-evidence breakdown.

## Predictive maintenance method

1. **Acquire** a 1024-sample velocity window at 2 kHz (0.512 s, 1.95 Hz bins),
   AC-coupled and DC-removed; sample the CT burden over the same window.
2. **Extract** RMS velocity (ISO 10816-3 measurand), vibration and current crest
   factors, and Goertzel amplitudes at 1×, 2× and the 4×..15× bearing band.
   Goertzel costs ~4 multiplies per sample and avoids an FFT on the MCU.
3. **Classify severity** against ISO 10816-3:1998 Table 2 (A/B, B/C, C/D) for
   the configured machine group.
4. **Isolate the fault** from a signature matrix:

   | Signature | Band | Threshold | Typical cause |
   | --- | --- | --- | --- |
   | Rotor unbalance | 1× | 0.80 × B/C limit | Mass imbalance, coupling wear |
   | Misalignment | 2× | 0.50 × B/C limit | Shaft/coupling offset, soft foot |
   | Bearing wear | 4×..15× | 0.25 × B/C limit | Raceway/spalling defects |
   | Electrical unbalance | current | 3 % (NEMA MG-1) | Supply asymmetry, winding fault |

   Evidence ≥ 0.85 raises a fault; the highest-scoring signature is reported
   with its evidence so the call is auditable.
5. **Estimate RUL** by least-squares fitting `ln(rms) = a + b·t` over the
   hourly trend ring buffer and solving for the zone C/D boundary. Flat or
   improving trends return "no degradation detected" (5 years) rather than a
   fabricated date.

> RUL is a trend extrapolation, not a certified prognosis. Confirm with a
> baseline survey and oil analysis before scheduling intrusive work.

## Figures

`assets/` is generated, not hand-drawn:

```bash
pip install -r requirements.txt
python scripts/generate_assets.py     # 3 × 300 dpi PNG, deterministic (seed 7)
```

## Assumptions

- Machine group: ISO 10816-3 **group 2, rigid mounting** (15–300 kW) by default;
  change `g_isoGroup` in `firmware_esp32/src/main.cpp` or the dashboard sidebar.
- VFD slave id 1, holding registers 40001–40010, 115 200 8N1.
- MQTT broker `10.20.0.5:1883`, topic `plant/line1/pump01/telemetry`.
- Accelerometer 10 mV per mm/s; CT burden 15 A/V (50 A full scale).
- MTBF/MTTR tiles use a clearly-labelled demo fleet dataset; wire them to the
  historian in production.

## References

- ISO 10816-3:1998, *Mechanical vibration — Evaluation of machine vibration by
  measurements on non-rotating parts*, Table 2 (zone boundaries).
- NEMA MG-1, *Motors and Generators* — 3 % phase-current unbalance limit.
- Modbus Application Protocol Specification V1.1b3; Modbus Messaging on TCP/IP
  Implementation Guide V1.0b.

## License

MIT, see [LICENSE](LICENSE). Author: Iliass Kjaja, electrical engineering and automation student. This is a simulation and teaching project, not a certified engineering tool.
