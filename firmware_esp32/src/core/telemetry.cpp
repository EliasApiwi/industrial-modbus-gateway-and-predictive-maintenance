#include "telemetry.h"

#include <cstdio>

namespace edge {

std::size_t telemetry_json(const TelemetrySample &s, char *buf, std::size_t cap) {
  if (buf == nullptr || cap == 0) return 0;
  const int n = std::snprintf(
      buf, cap,
      "{\"device\":\"%s\",\"ts_ms\":%llu,"
      "\"v\":[%.1f,%.1f,%.1f],\"i\":[%.2f,%.2f,%.2f],"
      "\"f_vfd\":%.2f,\"t_bearing\":%.1f,"
      "\"vib_rms\":%.2f,\"vib_crest\":%.2f,"
      "\"i_rms\":%.2f,\"i_crest\":%.2f,"
      "\"band_1x\":%.2f,\"band_2x\":%.2f,\"band_hf\":%.2f,"
      "\"i_unbalance\":%.2f,\"iso_zone\":\"%s\","
      "\"fault\":\"%s\",\"fault_evidence\":%.2f,\"rul_h\":%.0f}",
      s.device_id ? s.device_id : "unknown",
      static_cast<unsigned long long>(s.ts_ms), s.voltage_l1, s.voltage_l2,
      s.voltage_l3, s.current_l1, s.current_l2, s.current_l3, s.vfd_frequency_hz,
      s.bearing_temp_c, s.vibration_rms_mm_s, s.vibration_crest, s.current_rms_a,
      s.current_crest, s.band_1x,
      s.band_2x, s.band_hf, s.current_unbalance_pct,
      vibration_zone_name(s.zone), fault_code_name(s.fault), s.fault_evidence,
      s.rul_hours);
  if (n < 0 || static_cast<std::size_t>(n) >= cap) return 0;
  return static_cast<std::size_t>(n);
}

}  // namespace edge
