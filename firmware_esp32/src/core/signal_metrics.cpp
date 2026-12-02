#include "signal_metrics.h"

#include <cmath>

namespace edge {

double rms(const float *x, std::size_t n) {
  if (x == nullptr || n == 0) return 0.0;
  double acc = 0.0;
  for (std::size_t i = 0; i < n; ++i) acc += static_cast<double>(x[i]) * x[i];
  return std::sqrt(acc / static_cast<double>(n));
}

double peak(const float *x, std::size_t n) {
  if (x == nullptr || n == 0) return 0.0;
  double p = 0.0;
  for (std::size_t i = 0; i < n; ++i) {
    const double a = std::fabs(static_cast<double>(x[i]));
    if (a > p) p = a;
  }
  return p;
}

double crest_factor(const float *x, std::size_t n) {
  const double r = rms(x, n);
  if (r <= 0.0) return 0.0;
  return peak(x, n) / r;
}

double goertzel_amplitude(const float *x, std::size_t n, double fs, double f_target) {
  if (x == nullptr || n < 2 || fs <= 0.0) return 0.0;
  const double k = f_target / fs;
  if (k <= 0.0 || k >= 0.5) return 0.0;  // DC or above Nyquist: not observable
  const double w = 2.0 * M_PI * k;
  const double coeff = 2.0 * std::cos(w);
  double s1 = 0.0, s2 = 0.0;
  for (std::size_t i = 0; i < n; ++i) {
    const double s0 = static_cast<double>(x[i]) + coeff * s1 - s2;
    s2 = s1;
    s1 = s0;
  }
  // Amplitude of a real sinusoid of amplitude A at bin k gives
  // |X| = A * n / 2; invert that relation.
  const double power = s1 * s1 + s2 * s2 - coeff * s1 * s2;
  return 2.0 * std::sqrt(std::fmax(power, 0.0)) / static_cast<double>(n);
}

double harmonic_band_amplitude(const float *x, std::size_t n, double fs,
                               double f0, unsigned k_lo, unsigned k_hi) {
  // RSS of the per-harmonic amplitudes in the band (amplitudes, not powers).
  double acc = 0.0;
  for (unsigned k = k_lo; k <= k_hi; ++k) {
    const double a = goertzel_amplitude(x, n, fs, f0 * static_cast<double>(k));
    acc += a * a;
  }
  return std::sqrt(acc);
}

uint16_t pack_hundredths(double value) {
  if (value <= 0.0) return 0;
  const double scaled = value * 100.0 + 0.5;
  if (scaled >= 65535.0) return 65535;
  return static_cast<uint16_t>(scaled);
}

double unpack_hundredths(uint16_t raw) {
  return static_cast<double>(raw) / 100.0;
}

}  // namespace edge
