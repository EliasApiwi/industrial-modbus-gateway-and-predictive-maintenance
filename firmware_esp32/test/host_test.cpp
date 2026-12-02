// Host test harness for the edge-node core logic (no hardware required).
// Build & run:  make -C firmware_esp32 test
#include <cmath>
#include <cstdio>
#include <cstring>

#include "condition_monitor.h"
#include "signal_metrics.h"
#include "telemetry.h"

namespace {

int g_checks = 0;
int g_failures = 0;

void check(bool cond, const char *what, const char *file, int line) {
  ++g_checks;
  if (!cond) {
    ++g_failures;
    std::printf("FAIL %s:%d  %s\n", file, line, what);
  }
}

bool close_to(double a, double b, double tol) { return std::fabs(a - b) <= tol; }

#define CHECK(cond) check((cond), #cond, __FILE__, __LINE__)
#define CHECK_NEAR(a, b, tol) \
  check(close_to((a), (b), (tol)), #a " ~= " #b, __FILE__, __LINE__)

constexpr double kFs = 2000.0;
constexpr std::size_t kN = 2048;  // 2048 @ 2 kHz => 0.9766 Hz bins
constexpr double kF0 = kFs * 64.0 / static_cast<double>(kN);  // 62.5 Hz exact bin

void fill_sine(float *x, std::size_t n, double amp, double freq, double phase = 0.0) {
  for (std::size_t i = 0; i < n; ++i) {
    x[i] = static_cast<float>(amp * std::sin(2.0 * M_PI * freq * i / kFs + phase));
  }
}

void fill_multi(float *x, std::size_t n, double a1, double a2, double a3) {
  for (std::size_t i = 0; i < n; ++i) {
    const double t = static_cast<double>(i) / kFs;
    x[i] = static_cast<float>(a1 * std::sin(2.0 * M_PI * 1.0 * kF0 * t) +
                              a2 * std::sin(2.0 * M_PI * 2.0 * kF0 * t + 0.3) +
                              a3 * std::sin(2.0 * M_PI * 8.0 * kF0 * t + 1.1));
  }
}

void test_signal_metrics() {
  float sine[kN];
  fill_sine(sine, kN, 2.0, kF0);

  CHECK_NEAR(edge::rms(sine, kN), 2.0 / std::sqrt(2.0), 1e-6);
  CHECK_NEAR(edge::crest_factor(sine, kN), std::sqrt(2.0), 1e-3);
  CHECK_NEAR(edge::goertzel_amplitude(sine, kN, kFs, kF0), 2.0, 1e-6);

  // Energy outside the excited bin must not leak into a distant bin.
  CHECK(edge::goertzel_amplitude(sine, kN, kFs, 7.0 * kF0) < 1e-3);

  float mixed[kN];
  fill_multi(mixed, kN, 2.0, 1.0, 0.5);
  CHECK_NEAR(edge::goertzel_amplitude(mixed, kN, kFs, kF0), 2.0, 1e-2);
  CHECK_NEAR(edge::harmonic_band_amplitude(mixed, kN, kFs, kF0, 1, 3),
             std::sqrt(4.0 + 1.0), 1e-2);
  CHECK_NEAR(edge::harmonic_band_amplitude(mixed, kN, kFs, kF0, 8, 8), 0.5, 1e-2);

  // Guard rails: empty / null windows, DC and Nyquist targets.
  CHECK(edge::rms(nullptr, 0) == 0.0);
  CHECK(edge::crest_factor(sine, 0) == 0.0);
  CHECK(edge::goertzel_amplitude(sine, kN, kFs, 0.0) == 0.0);
  CHECK(edge::goertzel_amplitude(sine, kN, kFs, kFs / 2.0) == 0.0);

  // Fixed-point packing used by the Modbus image.
  CHECK(edge::pack_hundredths(3.14159) == 314);
  CHECK(edge::pack_hundredths(0.004) == 0);
  CHECK(edge::pack_hundredths(-1.0) == 0);
  CHECK(edge::pack_hundredths(1000.0) == 65535);
  CHECK_NEAR(edge::unpack_hundredths(edge::pack_hundredths(4.5)), 4.5, 1e-9);
}

void test_iso10816() {
  using edge::IsoGroup;
  using edge::VibrationZone;

  const edge::IsoLimits g1 = edge::iso10816_3_limits(IsoGroup::Group1_Rigid);
  CHECK_NEAR(g1.ab, 2.3, 0.0);
  CHECK_NEAR(g1.bc, 4.5, 0.0);
  CHECK_NEAR(g1.cd, 7.1, 0.0);

  // Boundaries are exclusive on the lower zone (rms < ab => A).
  CHECK(edge::iso10816_3_zone(1.39, IsoGroup::Group2_Rigid) == VibrationZone::ZoneA);
  CHECK(edge::iso10816_3_zone(1.40, IsoGroup::Group2_Rigid) == VibrationZone::ZoneB);
  CHECK(edge::iso10816_3_zone(2.79, IsoGroup::Group2_Rigid) == VibrationZone::ZoneB);
  CHECK(edge::iso10816_3_zone(2.80, IsoGroup::Group2_Rigid) == VibrationZone::ZoneC);
  CHECK(edge::iso10816_3_zone(4.49, IsoGroup::Group2_Rigid) == VibrationZone::ZoneC);
  CHECK(edge::iso10816_3_zone(4.50, IsoGroup::Group2_Rigid) == VibrationZone::ZoneD);
  CHECK(edge::iso10816_3_zone(0.5, IsoGroup::Group1_Flexible) == VibrationZone::ZoneA);
  CHECK(edge::iso10816_3_zone(11.0, IsoGroup::Group1_Flexible) == VibrationZone::ZoneD);

  CHECK(std::strcmp(edge::vibration_zone_name(VibrationZone::ZoneC), "C") == 0);
}

void test_current_unbalance() {
  CHECK_NEAR(edge::phase_unbalance_pct(10.0, 10.0, 10.0), 0.0, 1e-12);
  CHECK_NEAR(edge::phase_unbalance_pct(10.3, 10.0, 10.0), 100.0 * 0.2 / 10.1, 1e-9);
  CHECK(edge::phase_unbalance_pct(0.0, 0.0, 0.0) == 0.0);
}

void test_fault_classification() {
  using edge::FaultCode;
  using edge::IsoGroup;
  using edge::SpectrumFeatures;

  const IsoGroup g = IsoGroup::Group2_Rigid;  // bc = 2.8 mm/s

  SpectrumFeatures healthy{1.2, 1.5, 0.5, 0.2, 0.1};
  CHECK(edge::classify(healthy, 0.8, g).primary == FaultCode::None);

  SpectrumFeatures unbalance{3.1, 1.6, 2.4, 0.4, 0.2};
  CHECK(edge::classify(unbalance, 1.0, g).primary == FaultCode::RotorUnbalance);

  SpectrumFeatures misalignment{2.2, 1.7, 0.7, 1.5, 0.2};
  CHECK(edge::classify(misalignment, 1.0, g).primary == FaultCode::Misalignment);

  SpectrumFeatures bearing{2.0, 2.2, 0.8, 0.3, 0.9};
  CHECK(edge::classify(bearing, 1.0, g).primary == FaultCode::BearingWear);

  SpectrumFeatures electrical{1.4, 1.5, 0.4, 0.2, 0.1};
  CHECK(edge::classify(electrical, 5.0, g).primary == FaultCode::PhaseUnbalance);

  // Evidence scales with signature strength and is reported alongside.
  const edge::FaultAssessment a = edge::classify(unbalance, 1.0, g);
  CHECK(a.evidence >= 0.85);
  CHECK(a.score_unbalance > a.score_misalignment);
}

void test_rul() {
  edge::TrendPoint history[31];
  const double growth = 0.001;  // per hour
  for (int i = 0; i <= 30; ++i) {
    history[i].age_hours = 24.0 * i;
    history[i].rms_mm_s = 1.5 * std::exp(growth * history[i].age_hours);
  }
  const double failure = 4.5;  // ISO 10816-3 group 2 rigid zone C/D
  const double expected = std::log(failure / 1.5) / growth - history[30].age_hours;
  CHECK_NEAR(edge::remaining_useful_life_h(history, 31, failure), expected, 1e-6);

  edge::TrendPoint flat[5];
  for (int i = 0; i < 5; ++i) {
    flat[i].age_hours = 100.0 * i;
    flat[i].rms_mm_s = 1.2;
  }
  CHECK(edge::remaining_useful_life_h(flat, 5, failure) == edge::kStableRulHours);
  CHECK(edge::remaining_useful_life_h(flat, 2, failure) == edge::kStableRulHours);

  edge::TrendPoint doomed[3] = {{0.0, 4.0}, {10.0, 5.0}, {20.0, 6.0}};
  CHECK(edge::remaining_useful_life_h(doomed, 3, 4.5) == 0.0);
}

void test_telemetry() {
  edge::TelemetrySample s{};
  s.device_id = "edge-pump01";
  s.ts_ms = 123456;
  s.voltage_l1 = 400.2;
  s.voltage_l2 = 399.8;
  s.voltage_l3 = 401.1;
  s.current_l1 = 12.34;
  s.current_l2 = 12.10;
  s.current_l3 = 12.55;
  s.vfd_frequency_hz = 29.50;
  s.bearing_temp_c = 63.4;
  s.vibration_rms_mm_s = 3.42;
  s.vibration_crest = 1.71;
  s.current_rms_a = 12.33;
  s.current_crest = 1.42;
  s.band_1x = 2.10;
  s.band_2x = 0.45;
  s.band_hf = 0.22;
  s.current_unbalance_pct = 1.80;
  s.zone = edge::VibrationZone::ZoneC;
  s.fault = edge::FaultCode::RotorUnbalance;
  s.fault_evidence = 1.12;
  s.rul_hours = 380.0;

  char buf[768];
  const std::size_t n = edge::telemetry_json(s, buf, sizeof(buf));
  CHECK(n > 0);
  CHECK(std::strstr(buf, "\"device\":\"edge-pump01\"") != nullptr);
  CHECK(std::strstr(buf, "\"iso_zone\":\"C\"") != nullptr);
  CHECK(std::strstr(buf, "\"fault\":\"RotorUnbalance\"") != nullptr);
  CHECK(std::strstr(buf, "\"vib_rms\":3.42") != nullptr);
  CHECK(std::strstr(buf, "\"i_crest\":1.42") != nullptr);
  CHECK(std::strstr(buf, "\"i_rms\":12.33") != nullptr);

  // Undersized buffer must fail cleanly instead of truncating.
  char tiny[16];
  CHECK(edge::telemetry_json(s, tiny, sizeof(tiny)) == 0);
}

}  // namespace

int main() {
  test_signal_metrics();
  test_iso10816();
  test_current_unbalance();
  test_fault_classification();
  test_rul();
  test_telemetry();

  std::printf("%d checks, %d failures\n", g_checks, g_failures);
  return g_failures == 0 ? 0 : 1;
}
