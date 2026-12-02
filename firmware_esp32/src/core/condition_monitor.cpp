#include "condition_monitor.h"

#include <algorithm>
#include <cmath>

namespace edge {

IsoLimits iso10816_3_limits(IsoGroup group) {
  switch (group) {
    case IsoGroup::Group1_Rigid:    return {2.3, 4.5, 7.1};
    case IsoGroup::Group1_Flexible: return {3.5, 7.1, 11.0};
    case IsoGroup::Group2_Rigid:    return {1.4, 2.8, 4.5};
    case IsoGroup::Group2_Flexible: return {2.3, 4.5, 7.1};
  }
  return {1.4, 2.8, 4.5};
}

VibrationZone iso10816_3_zone(double rms_mm_s, IsoGroup group) {
  const IsoLimits lim = iso10816_3_limits(group);
  if (rms_mm_s < lim.ab) return VibrationZone::ZoneA;
  if (rms_mm_s < lim.bc) return VibrationZone::ZoneB;
  if (rms_mm_s < lim.cd) return VibrationZone::ZoneC;
  return VibrationZone::ZoneD;
}

const char *vibration_zone_name(VibrationZone zone) {
  switch (zone) {
    case VibrationZone::ZoneA: return "A";
    case VibrationZone::ZoneB: return "B";
    case VibrationZone::ZoneC: return "C";
    case VibrationZone::ZoneD: return "D";
  }
  return "?";
}

double phase_unbalance_pct(double ia, double ib, double ic) {
  const double mean = (ia + ib + ic) / 3.0;
  if (mean <= 0.0) return 0.0;
  const double dmax = std::fmax(std::fabs(ia - mean),
                                std::fmax(std::fabs(ib - mean), std::fabs(ic - mean)));
  return 100.0 * dmax / mean;
}

const char *fault_code_name(FaultCode code) {
  switch (code) {
    case FaultCode::None:           return "None";
    case FaultCode::RotorUnbalance: return "RotorUnbalance";
    case FaultCode::Misalignment:   return "Misalignment";
    case FaultCode::BearingWear:    return "BearingWear";
    case FaultCode::PhaseUnbalance: return "PhaseUnbalance";
  }
  return "Unknown";
}

FaultAssessment classify(const SpectrumFeatures &f, double current_unbalance_pct,
                         IsoGroup group) {
  const IsoLimits lim = iso10816_3_limits(group);
  const double guard = 1e-6;

  // Signature thresholds (documented in README "Fault signature matrix"):
  //  - unbalance: 1x band at 80 % of the zone B/C limit
  //  - misalignment: 2x band at 50 % of the zone B/C limit
  //  - bearing: HF band (4x..15x) at 25 % of the zone B/C limit
  //  - electrical: NEMA MG-1 3 % current unbalance
  FaultAssessment r;
  r.score_unbalance = f.band_1x / (0.80 * lim.bc + guard);
  r.score_misalignment = f.band_2x / (0.50 * lim.bc + guard);
  r.score_bearing = f.band_hf / (0.25 * lim.bc + guard);
  r.score_unbalance_elec = current_unbalance_pct / 3.0;

  struct Candidate {
    FaultCode code;
    double score;
  };
  const Candidate candidates[] = {
      {FaultCode::RotorUnbalance, r.score_unbalance},
      {FaultCode::Misalignment, r.score_misalignment},
      {FaultCode::BearingWear, r.score_bearing},
      {FaultCode::PhaseUnbalance, r.score_unbalance_elec},
  };

  FaultCode best = FaultCode::None;
  double best_score = 0.0;
  for (const Candidate &c : candidates) {
    if (c.score > best_score) {
      best_score = c.score;
      best = c.code;
    }
  }

  // Evidence below this threshold is treated as normal process noise.
  if (best_score < 0.85) {
    r.primary = FaultCode::None;
    r.evidence = best_score;
    return r;
  }
  r.primary = best;
  r.evidence = best_score;
  return r;
}

double remaining_useful_life_h(const TrendPoint *history, std::size_t n,
                               double failure_mm_s) {
  if (history == nullptr || n < 3 || failure_mm_s <= 0.0) return kStableRulHours;

  // Least-squares fit of ln(rms) = a + b * t over the trend window.
  double sum_t = 0.0, sum_y = 0.0, sum_tt = 0.0, sum_ty = 0.0;
  std::size_t used = 0;
  double last_t = 0.0, last_rms = 0.0;
  for (std::size_t i = 0; i < n; ++i) {
    if (history[i].rms_mm_s <= 0.0) continue;
    const double t = history[i].age_hours;
    const double y = std::log(history[i].rms_mm_s);
    sum_t += t;
    sum_y += y;
    sum_tt += t * t;
    sum_ty += t * y;
    if (t >= last_t) {
      last_t = t;
      last_rms = history[i].rms_mm_s;
    }
    ++used;
  }
  if (used < 3) return kStableRulHours;

  const double m = static_cast<double>(used);
  const double denom = m * sum_tt - sum_t * sum_t;
  if (std::fabs(denom) < 1e-9) return kStableRulHours;

  const double b = (m * sum_ty - sum_t * sum_y) / denom;
  const double a = (sum_y - b * sum_t) / m;

  if (b <= 0.0) return kStableRulHours;  // flat or improving trend

  // Solve exp(a + b*t_fail) = failure for t_fail, then subtract last age.
  const double t_fail = (std::log(failure_mm_s) - a) / b;
  const double rul = t_fail - last_t;
  if (rul <= 0.0) return 0.0;
  if (rul > 10.0 * kStableRulHours) return 10.0 * kStableRulHours;
  (void)last_rms;
  return rul;
}

}  // namespace edge
