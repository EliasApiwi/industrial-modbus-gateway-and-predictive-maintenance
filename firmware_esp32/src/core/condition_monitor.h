#pragma once
// =============================================================================
// condition_monitor.h - ISO 10816-3 severity zones, fault signatures and RUL.
// Pure ISO C++17 (host-testable). Threshold values are the published ISO
// 10816-3:1998 Table 2 evaluation-group boundaries in mm/s RMS.
// =============================================================================

#include <cstddef>
#include <cstdint>

#include "signal_metrics.h"

namespace edge {

// ISO 10816-3 machine evaluation groups.
//   Group 1: large machines, 300 kW .. 50 MW
//   Group 2: medium machines, 15 .. 300 kW  (typical pump/compressor duty)
enum class IsoGroup : uint8_t {
  Group1_Rigid,
  Group1_Flexible,
  Group2_Rigid,
  Group2_Flexible,
};

struct IsoLimits {
  double ab;  // mm/s, zone A/B boundary (new machine acceptance)
  double bc;  // mm/s, zone B/C boundary (restricted long-term operation)
  double cd;  // mm/s, zone C/D boundary (vibration causes damage)
};

// A/B/C/D zones per ISO 10816-3 Table 2.
IsoLimits iso10816_3_limits(IsoGroup group);

enum class VibrationZone : uint8_t { ZoneA = 0, ZoneB, ZoneC, ZoneD };

VibrationZone iso10816_3_zone(double rms_mm_s, IsoGroup group);
const char *vibration_zone_name(VibrationZone zone);

// Phase-current unbalance in percent, NEMA MG-1 definition:
// 100 * max deviation from mean / mean of the three line currents.
struct CurrentHealth {
  double ia, ib, ic;         // line currents, A
  double unbalance_pct;      // 0..~100
  double crest_factor;       // max of per-phase crest factors (electrical stress)
};
double phase_unbalance_pct(double ia, double ib, double ic);

enum class FaultCode : uint8_t {
  None = 0,
  RotorUnbalance = 1,
  Misalignment = 2,
  BearingWear = 3,
  PhaseUnbalance = 4,
};

const char *fault_code_name(FaultCode code);

// Fault signature evidence, normalised so that >= 1.0 means "signature
// threshold crossed". Standard vibration signatures (1x = unbalance,
// 2x = misalignment, 4x..15x HF band = bearing defects) plus the electrical
// unbalance signature from the NEMA MG-1 3 % limit.
struct FaultAssessment {
  FaultCode primary;     // highest-evidence fault
  double evidence;       // normalised evidence of `primary`, 0..~
  double score_unbalance;
  double score_misalignment;
  double score_bearing;
  double score_unbalance_elec;
};

FaultAssessment classify(const SpectrumFeatures &f, double current_unbalance_pct,
                         IsoGroup group);

// Remaining useful life from an RMS trend. Fits an exponential degradation
// model  rms(t) = exp(a + b*t)  by least squares on ln(rms) and returns hours
// until `failure_mm_s` (the ISO zone C/D boundary). If the machine is stable
// or improving (b <= 0), returns kStableRulHours. Never returns < 0.
struct TrendPoint {
  double age_hours;   // hours since commissioning / trend start
  double rms_mm_s;
};

constexpr double kStableRulHours = 43800.0;  // 5 years: "no degradation detected"

double remaining_useful_life_h(const TrendPoint *history, std::size_t n,
                               double failure_mm_s);

}  // namespace edge
