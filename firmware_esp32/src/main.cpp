// =============================================================================
// main.cpp - IIoT edge node for pump/compressor condition monitoring
//
// Flow:
//   RS-485 Modbus RTU master  ->  snapshot of VFD/slave registers
//   ADC vibration window      ->  RMS, crest factor, 1x/2x/HF bands
//   ISO 10816-3 + signatures  ->  zone, fault class, RUL
//   register image            ->  Modbus TCP server (:502) for SCADA
//   MQTT JSON                 ->  broker / historian / analytics
//
// All numerics live in src/core (host-tested). This file only moves bytes and
// services timers; keep it that way so the logic stays verifiable off-target.
// =============================================================================

#include <Arduino.h>
#include <Ethernet.h>
#include <ModbusIP.h>
#include <ModbusRTU.h>
#include <PubSubClient.h>
#include <SPI.h>

#include "config.h"
#include "core/condition_monitor.h"
#include "core/signal_metrics.h"
#include "core/telemetry.h"

namespace {

// Register image shared between the RTU poll and the TCP server.
// offsets 0..9   : slave-provided (40001..40010)
// offsets 10..19 : edge-computed       (40011..40020)
constexpr uint32_t kImageRegs = 20;
uint16_t g_regs[kImageRegs];
float g_vibration[VIBRATION_WINDOW];
float g_current[VIBRATION_WINDOW];
edge::TelemetrySample g_sample{};

ModbusRTU mbRtu;
ModbusIP mbTcp;
EthernetClient ethClient;
PubSubClient mqtt(ethClient);

uint32_t g_lastPoll = 0;
uint32_t g_lastVibration = 0;
uint32_t g_lastTelemetry = 0;
uint32_t g_bootMs = 0;
bool g_pollBusy = false;
edge::IsoGroup g_isoGroup = edge::IsoGroup::Group2_Rigid;

// Rolling one-point-per-hour vibration trend (RAM only; a production build
// persists it to NVS so the RUL estimate bridges power cycles).
constexpr uint32_t kTrendLen = 72;
edge::TrendPoint g_trend[kTrendLen];
uint32_t g_trendCount = 0;
uint32_t g_lastTrendHour = 0;

bool onPollDone(Modbus::ResultCode event, uint16_t, void *) {
  g_pollBusy = false;
  return event == Modbus::EX_SUCCESS;
}

void setupEthernet() {
  SPI.begin(PIN_ETH_SCK, PIN_ETH_MISO, PIN_ETH_MOSI, PIN_ETH_CS);
  Ethernet.init(PIN_ETH_CS);
  pinMode(PIN_ETH_RST, OUTPUT);
  digitalWrite(PIN_ETH_RST, HIGH);
  delay(250);  // W5500 power-on reset settle (datasheet tPOR)

  if (USE_DHCP) {
    Ethernet.begin(const_cast<uint8_t *>(MAC));
  } else {
    IPAddress ip(STATIC_IP);
    IPAddress gw(GATEWAY);
    IPAddress sn(SUBNET);
    Ethernet.begin(const_cast<uint8_t *>(MAC), ip, gw, gw, sn);
  }

  Serial.printf("[eth] link %s, ip %s\n", Ethernet.linkStatus() == LinkON ? "up" : "down",
                Ethernet.localIP().toString().c_str());
}

// Blocking single-shot acquisition of the vibration and CT windows. 0.5 s at
// 2 kHz; a production build would stream I2S/ADC-DMA into a ring buffer
// instead, this keeps the reference implementation dependency-free. Called
// once per 5 s.
void acquireAnalogWindows() {
  const uint32_t periodUs = static_cast<uint32_t>(1e6f / VIBRATION_FS_HZ);
  double sum_vib = 0.0;
  double sum_cur = 0.0;
  uint32_t t0 = micros();

  for (uint32_t i = 0; i < VIBRATION_WINDOW; ++i) {
    while (micros() - t0 < i * periodUs) {
      // busy-wait: deterministic pacing beats jitter from delayMicroseconds
    }
    const float vib_v = analogReadMilliVolts(PIN_VIBRATION_ADC) / 1000.0f;
    const float cur_v = analogReadMilliVolts(PIN_CURRENT_ADC) / 1000.0f;
    g_vibration[i] = (vib_v - ADC_VREF_V / 2.0f) * SENSOR_MM_S_PER_V;
    g_current[i] = (cur_v - ADC_VREF_V / 2.0f) * CURRENT_A_PER_V;
    sum_vib += g_vibration[i];
    sum_cur += g_current[i];
  }

  // Remove any residual DC bias so RMS reflects the AC component only.
  const float mean_vib = static_cast<float>(sum_vib / VIBRATION_WINDOW);
  const float mean_cur = static_cast<float>(sum_cur / VIBRATION_WINDOW);
  for (uint32_t i = 0; i < VIBRATION_WINDOW; ++i) {
    g_vibration[i] -= mean_vib;
    g_current[i] -= mean_cur;
  }
}

void updateDerivedRegisters() {
  const double f0 = g_regs[6] * 0.01;  // VFD output frequency, Hz
  edge::SpectrumFeatures feat{};
  feat.rms_mm_s = edge::rms(g_vibration, VIBRATION_WINDOW);
  feat.crest = edge::crest_factor(g_vibration, VIBRATION_WINDOW);
  if (f0 > 1.0) {
    feat.band_1x = edge::goertzel_amplitude(g_vibration, VIBRATION_WINDOW,
                                            VIBRATION_FS_HZ, f0);
    feat.band_2x = edge::goertzel_amplitude(g_vibration, VIBRATION_WINDOW,
                                            VIBRATION_FS_HZ, 2.0 * f0);
    feat.band_hf = edge::harmonic_band_amplitude(g_vibration, VIBRATION_WINDOW,
                                                 VIBRATION_FS_HZ, f0, 4, 15);
  }

  const double ia = g_regs[3] * 0.01;
  const double ib = g_regs[4] * 0.01;
  const double ic = g_regs[5] * 0.01;
  const double unbalance = edge::phase_unbalance_pct(ia, ib, ic);
  const double current_rms = edge::rms(g_current, VIBRATION_WINDOW);
  const double current_crest = edge::crest_factor(g_current, VIBRATION_WINDOW);

  const edge::FaultAssessment fault = edge::classify(feat, unbalance, g_isoGroup);
  const edge::VibrationZone zone = edge::iso10816_3_zone(feat.rms_mm_s, g_isoGroup);

  // Register image 40011..40020 (offsets 10..19).
  g_regs[10] = edge::pack_hundredths(feat.rms_mm_s);
  g_regs[11] = edge::pack_hundredths(feat.crest);
  g_regs[12] = edge::pack_hundredths(current_crest);
  g_regs[13] = edge::pack_hundredths(feat.band_1x);
  g_regs[14] = edge::pack_hundredths(feat.band_2x);
  g_regs[15] = edge::pack_hundredths(feat.band_hf);
  g_regs[16] = edge::pack_hundredths(unbalance);
  g_regs[17] = static_cast<uint16_t>(zone);
  g_regs[18] = static_cast<uint16_t>(fault.primary);

  uint32_t alarms = 0;
  if (zone == edge::VibrationZone::ZoneC) alarms |= ALARM_WARN;
  if (zone == edge::VibrationZone::ZoneD) alarms |= ALARM_TRIP;
  if (fault.primary != edge::FaultCode::None) alarms |= ALARM_FAULT;
  g_regs[19] = static_cast<uint16_t>(alarms);

  g_sample.device_id = DEVICE_ID;
  g_sample.ts_ms = millis();
  g_sample.voltage_l1 = g_regs[0] * 0.1;
  g_sample.voltage_l2 = g_regs[1] * 0.1;
  g_sample.voltage_l3 = g_regs[2] * 0.1;
  g_sample.current_l1 = ia;
  g_sample.current_l2 = ib;
  g_sample.current_l3 = ic;
  g_sample.vfd_frequency_hz = f0;
  g_sample.bearing_temp_c = g_regs[8] * 0.1;
  g_sample.vibration_rms_mm_s = feat.rms_mm_s;
  g_sample.vibration_crest = feat.crest;
  g_sample.current_rms_a = current_rms;
  g_sample.current_crest = current_crest;
  g_sample.band_1x = feat.band_1x;
  g_sample.band_2x = feat.band_2x;
  g_sample.band_hf = feat.band_hf;
  g_sample.current_unbalance_pct = unbalance;
  g_sample.zone = zone;
  g_sample.fault = fault.primary;
  g_sample.fault_evidence = fault.evidence;
  const edge::IsoLimits limits = edge::iso10816_3_limits(g_isoGroup);
  const uint32_t hour = (millis() - g_bootMs) / 3600000UL;
  if (g_trendCount == 0 || hour > g_lastTrendHour) {
    g_trend[g_trendCount % kTrendLen] = {static_cast<double>(hour), feat.rms_mm_s};
    if (g_trendCount < kTrendLen) ++g_trendCount;
    g_lastTrendHour = hour;
  }

  g_sample.rul_hours = edge::remaining_useful_life_h(g_trend, g_trendCount, limits.cd);

  Serial.printf("[vib] rms %.2f mm/s zone %s fault %s (%.2f) i_unb %.2f%%\n",
                feat.rms_mm_s, edge::vibration_zone_name(zone),
                edge::fault_code_name(fault.primary), fault.evidence, unbalance);
}

void publishTelemetry() {
  char payload[768];
  const size_t n = edge::telemetry_json(g_sample, payload, sizeof(payload));
  if (n == 0) {
    Serial.println("[mqtt] payload overflow");
    return;
  }
  if (!mqtt.connected()) {
    if (!mqtt.connect(MQTT_CLIENT_ID)) {
      Serial.printf("[mqtt] connect failed, rc=%d\n", mqtt.state());
      return;
    }
    Serial.println("[mqtt] connected");
  }
  if (!mqtt.publish(MQTT_TOPIC, payload)) {
    Serial.println("[mqtt] publish failed");
  }
}

}  // namespace

void setup() {
  Serial.begin(115200);
  delay(200);
  Serial.println("\n=== IIoT edge node: modbus gateway + condition monitoring ===");

  g_bootMs = millis();

  analogReadResolution(12);
  analogSetPinAttenuation(PIN_VIBRATION_ADC, ADC_11db);

  // RS-485 half duplex: DE/RE driven by the ModbusRTU stack around each frame.
  Serial1.begin(RS485_BAUD, SERIAL_8N1, PIN_RS485_RX, PIN_RS485_TX);
  mbRtu.begin(&Serial1, PIN_RS485_DE_RE);
  mbRtu.master();
  mbRtu.setTimeout(POLL_TIMEOUT_MS);

  setupEthernet();
  mbTcp.server(MODBUS_TCP_PORT);
  for (uint32_t i = 0; i < kImageRegs; ++i) mbTcp.addHreg(i, 0);

  mqtt.setServer(MQTT_HOST, MQTT_PORT);
  mqtt.setKeepAlive(30);
  mqtt.setBufferSize(sizeof(char) * 768);

  memset(g_regs, 0, sizeof(g_regs));
  Serial.println("[init] ready");
}

void loop() {
  mbRtu.task();
  mbTcp.task();

  const uint32_t now = millis();

  if (!g_pollBusy && now - g_lastPoll >= POLL_INTERVAL_MS) {
    g_lastPoll = now;
    g_pollBusy = true;
    if (!mbRtu.readHreg(SLAVE_ID, SLAVE_REG_BASE, g_regs, SLAVE_REG_COUNT, onPollDone)) {
      g_pollBusy = false;  // bus busy: retry next cycle
    }
  }

  if (now - g_lastVibration >= VIBRATION_PERIOD_MS) {
    g_lastVibration = now;
    acquireAnalogWindows();
    updateDerivedRegisters();
    for (uint32_t i = 0; i < kImageRegs; ++i) mbTcp.Hreg(i, g_regs[i]);
  }

  if (now - g_lastTelemetry >= TELEMETRY_PERIOD_MS) {
    g_lastTelemetry = now;
    publishTelemetry();
    mqtt.loop();
  }
}
