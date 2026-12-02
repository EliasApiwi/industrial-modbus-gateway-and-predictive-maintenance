#pragma once
// =============================================================================
// signal_metrics.h - host-testable vibration/current DSP for the edge node.
// Pure ISO C++17: no Arduino, no ESP32 SDK, compiles on the host toolchain.
// =============================================================================

#include <cstddef>
#include <cstdint>

namespace edge {

// Metrics computed over one AC-coupled sample window (velocity, mm/s).
struct SpectrumFeatures {
  double rms_mm_s;      // overall RMS velocity, ISO 10816-3 measurand
  double crest;         // peak / RMS of the same window
  double band_1x;       // 1x running-speed band amplitude, mm/s
  double band_2x;       // 2x running-speed band amplitude, mm/s
  double band_hf;       // bearing-defect band (4x..15x), mm/s
};

// Root-mean-square of a window. Empty or null windows return 0.
double rms(const float *x, std::size_t n);

// Peak (absolute max) of a window.
double peak(const float *x, std::size_t n);

// Crest factor = peak / RMS. Sine => sqrt(2) ~ 1.414.
double crest_factor(const float *x, std::size_t n);

// Goertzel single-bin amplitude estimate at f_target over a window sampled at
// fs. Cheaper than an FFT when only a few spectral bands are needed on an MCU.
double goertzel_amplitude(const float *x, std::size_t n, double fs, double f_target);

// Sum of Goertzel amplitudes for every harmonic k*f0 inside [k_lo, k_hi].
double harmonic_band_amplitude(const float *x, std::size_t n, double fs,
                               double f0, unsigned k_lo, unsigned k_hi);

// Fixed-point packing used for Modbus holding registers and MQTT payloads:
// value stored in hundredths (2 decimal places), saturating at 65535.99.
uint16_t pack_hundredths(double value);
double   unpack_hundredths(uint16_t raw);

}  // namespace edge
