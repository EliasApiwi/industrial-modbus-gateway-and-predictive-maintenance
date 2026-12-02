#pragma once
// =============================================================================
// telemetry.h - MQTT JSON payload builder (pure C++17, host-testable).
// Fixed-size buffer, snprintf only: safe to call from the network task and
// never allocates on the heap.
// =============================================================================

#include <cstddef>
#include <cstdint>

#include "condition_monitor.h"

namespace edge {

// One evaluation cycle of the edge node: Modbus snapshot + derived metrics.
struct TelemetrySample {
  const char *device_id;
  uint64_t ts_ms;          // milliseconds since boot (gateway adds wall clock)
  double voltage_l1, voltage_l2, voltage_l3;  // V
  double current_l1, current_l2, current_l3;  // A
  double vfd_frequency_hz;
  double bearing_temp_c;
  double vibration_rms_mm_s;
  double vibration_crest;
  double current_rms_a;
  double current_crest;
  double band_1x, band_2x, band_hf;
  double current_unbalance_pct;
  VibrationZone zone;
  FaultCode fault;
  double fault_evidence;
  double rul_hours;
};

// Serialise to a compact JSON object. Returns the number of bytes written
// (excluding the NUL) or 0 when the buffer is too small. Always NUL-terminated
// on success.
std::size_t telemetry_json(const TelemetrySample &s, char *buf, std::size_t cap);

}  // namespace edge
