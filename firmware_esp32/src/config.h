#pragma once
// =============================================================================
// config.h - edge node wiring and deployment constants
// Target: ESP32-S3-DevKitC-1 + W5500 SPI Ethernet + MAX485 half-duplex RS-485.
// Pin numbers follow the dev-board silk (FSPI bank: SCK 12 / MISO 13 / MOSI 11)
// and the MAX485 breakout used in the wiring diagram; check your carrier board
// before flashing. Peripheral details (W5500 registers, MAX485 timing) live in
// their public libraries - nothing here pokes MCU registers directly.
// =============================================================================

// ---- RS-485 / MAX485 --------------------------------------------------------
constexpr int      PIN_RS485_DE_RE = 4;    // DE and /RE tied together
constexpr int      PIN_RS485_RX    = 5;    // UART1 RX  <- RO
constexpr int      PIN_RS485_TX    = 6;    // UART1 TX  -> DI
constexpr uint32_t RS485_BAUD      = 115200;  // matches the VFD slave, 8N1

// ---- W5500 Ethernet (SPI) ---------------------------------------------------
constexpr int PIN_ETH_CS   = 10;
constexpr int PIN_ETH_RST  = 14;
constexpr int PIN_ETH_SCK  = 12;
constexpr int PIN_ETH_MISO = 13;
constexpr int PIN_ETH_MOSI = 11;

// Plant OT network. Static address keeps the Modbus TCP server reachable for
// the SCADA poller even when DHCP is unavailable in the switchgear cabinet.
constexpr bool          USE_DHCP   = false;
constexpr uint8_t       MAC[]      = {0xDE, 0xAD, 0xBE, 0xEF, 0x01, 0x11};
constexpr uint8_t       STATIC_IP[] = {10, 20, 0, 42};
constexpr uint8_t       GATEWAY[]   = {10, 20, 0, 1};
constexpr uint8_t       SUBNET[]    = {255, 255, 255, 0};
constexpr uint16_t      MODBUS_TCP_PORT = 502;

// ---- Modbus slave (VFD / energy meter on the RS-485 bus) ---------------------
constexpr uint8_t  SLAVE_ID       = 1;
constexpr uint16_t SLAVE_REG_BASE = 0;    // holding register 40001
constexpr uint16_t SLAVE_REG_COUNT = 10;  // 40001..40010 (see README register map)
constexpr uint32_t POLL_INTERVAL_MS = 250;
constexpr uint32_t POLL_TIMEOUT_MS  = 500;

// ---- Analog front-end -------------------------------------------------------
constexpr int      PIN_VIBRATION_ADC = 1;       // ADC1_CH0, piezo via charge amp
constexpr int      PIN_CURRENT_ADC   = 2;       // ADC1_CH1, CT burden (crest factor)
constexpr float    VIBRATION_FS_HZ   = 2000.0f; // sampling rate of monitor window
constexpr uint32_t VIBRATION_WINDOW  = 1024;    // 0.512 s => 1.95 Hz bins
constexpr uint32_t VIBRATION_PERIOD_MS = 5000;  // one evaluation per 5 s
constexpr float    ADC_VREF_V        = 3.3f;
// Front-end calibration: 10 mV per mm/s velocity => 100 (mm/s)/V after the
// AC-coupling bias is removed. Replace with the value from your calibrator.
constexpr float    SENSOR_MM_S_PER_V = 100.0f;
// CT burden: 50 A full scale over 0..3.3 V (single CT used for the true crest
// factor; per-phase RMS currents arrive from the Modbus slave).
constexpr float    CURRENT_A_PER_V   = 15.0f;

// ---- MQTT uplink ------------------------------------------------------------
constexpr const char *MQTT_HOST      = "10.20.0.5";       // plant broker (OT VLAN)
constexpr uint16_t    MQTT_PORT      = 1883;
constexpr const char *MQTT_CLIENT_ID = "edge-pump01";
constexpr const char *MQTT_TOPIC     = "plant/line1/pump01/telemetry";
constexpr uint32_t    TELEMETRY_PERIOD_MS = 5000;
constexpr const char *DEVICE_ID      = "edge-pump01";

// ---- Reliability ------------------------------------------------------------
constexpr uint32_t ALARM_WARN  = 1u << 0;  // zone C
constexpr uint32_t ALARM_TRIP  = 1u << 1;  // zone D
constexpr uint32_t ALARM_FAULT = 1u << 2;  // classified mechanical fault
