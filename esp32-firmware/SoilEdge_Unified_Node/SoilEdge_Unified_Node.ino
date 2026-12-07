/*
 * ==============================================================================
 * SOIL-EDGE UNIFIED ESP32 FIRMWARE (NPK 7-in-1 RS485 + Edge AI + Dynamic Schema)
 * ==============================================================================
 * Matches Hardware Wiring Diagram (Direct 3.3V, No Resistors, Single Relay GPIO 23):
 *   - 12V -> LM2596 (5.00V) -> +5V BUS -> ESP32 VIN, 5V Pump Relay VCC (when untethered)
 *   - ESP32 3V3 -> +3V3 BUS -> HW-103 Soil, DHT11, Turbidity, Flow Sensor, MAX485
 *
 *   Pin Map:
 *   - GPIO 35 (ADC1_CH7) : HW-103 Soil Moisture Analog (3.3V, no transistor switch)
 *   - GPIO 4             : DHT11 Temp + Humidity (3.3V, 3-pin module)
 *   - GPIO 34 (ADC1_CH6) : Turbidity AO (3.3V direct, PCB switch on A, no divider)
 *   - GPIO 27            : Water Flow Hall Sensor SIG (3.3V direct, internal INPUT_PULLUP)
 *   - GPIO 16 (RX2)      : MAX485 RO (3.3V powered)
 *   - GPIO 17 (TX2)      : MAX485 DI
 *   - GPIO 18            : MAX485 RE (Receiver Enable; or RE+DE jumpered on 18)
 *   - GPIO 19            : MAX485 DE (Driver Enable, driven together with RE)
 *   - GPIO 23            : Single 5V Relay IN (K1 Water Pump / DC Motor, active-LOW)
 *   - GPIO 2             : Onboard LED (mirrors Pump state; no external wire)
 * ==============================================================================
 */

#include <WiFi.h>
#include <WebServer.h>
#include <HTTPClient.h>
#include <ArduinoJson.h>
#include <Preferences.h>
#include <math.h>
#include "DHT.h"

// ------------------------------------------------------------------------------
// 1. NETWORK & BACKEND CREDENTIALS
// ------------------------------------------------------------------------------
const char* WIFI_SSID             = "realme C67 5G";
const char* WIFI_PASSWORD         = "abhi#302";

const char* BACKEND_BASE_URL      = "http://172.16.58.216:8000"; // Match your PC's Wi-Fi IPv4 from ipconfig
const char* DEVICE_TOKEN          = "esp32_secret_token_123";
const char* SCHEMA_FEED_URL       = "http://172.16.58.216:8000/api/esp/schema";
const char* ESP_DEVICE_SECRET     = "soiledge_sec_esp32_token_981e80ce";

// ------------------------------------------------------------------------------
// 2. HARDWARE PINS (Exact match to wiring schematic)
// ------------------------------------------------------------------------------
#define DEFAULT_SOIL_PIN          35   // HW-103 Soil Moisture AO (GPIO 35, ADC1_CH7, no switch)
#define DEFAULT_DHT_PIN            4   // DHT11 Data Pin (GPIO 4, 3.3V direct)
#define DEFAULT_DHT_TYPE       DHT11
#define DEFAULT_TURBIDITY_PIN     34   // Turbidity Sensor AO (GPIO 34, 3.3V direct, no divider)
#define DEFAULT_FLOW_PIN          27   // Water Flow Hall Sensor (GPIO 27, internal INPUT_PULLUP)
#define DEFAULT_RELAY_PIN         23   // Single Relay IN: K1 Pump / DC Motor (GPIO 23 ONLY)
#define DEFAULT_FERT_VALVE_PIN    -1   // Disabled (-1 = single relay mode on GPIO 23; software telemetry flag only)
#define ONBOARD_LED_PIN            2   // Built-in LED mirrors Pump state (no external wire)
#define RELAY_ACTIVE_LOW        true   // 5V 1-channel relay module is active-LOW

// RS485 / MAX485 (3.3V powered) -> NPK 7-in-1 Modbus RTU
#define DEFAULT_RS485_RX_PIN      16   // MAX485 RO -> ESP32 RX2
#define DEFAULT_RS485_TX_PIN      17   // MAX485 DI -> ESP32 TX2
#define DEFAULT_RS485_RE_PIN      18   // MAX485 RE -> GPIO 18
#define DEFAULT_RS485_DE_PIN      19   // MAX485 DE -> GPIO 19
#define MODBUS_SLAVE_ID         0x01
#define MODBUS_TIMEOUT_MS        350

// Flow sensor calibration (YF-S201: 7.5 pulses/s = 1 L/min)
const float FLOW_K_FACTOR = 7.5f;

// Direct 3.3V turbidity calibration (no external voltage divider)
const float TURB_DIVIDER_RATIO = 1.0f;
const float TURB_V_CLEAR       = 2.80f; // Clear water baseline at 3.3V
const float TURB_V_MUDDY       = 1.60f; // Muddy water baseline (3000 NTU) at 3.3V

Preferences prefs;
HardwareSerial RS485Serial(2);

// ------------------------------------------------------------------------------
// 3. ACTIVE IN-MEMORY DYNAMIC CONFIGURATION STRUCT
// ------------------------------------------------------------------------------
struct EdgeConfig {
  char  schema_version[16];
  char  schema_checksum[32];
  char  device_id[32];
  char  zone_id[32];
  char  crop_name[32];

  // Dynamic Agronomic Thresholds
  float min_moisture_pct;
  float target_moisture_pct;
  float critical_wilting_pct;
  float saturation_cutoff_pct;
  float max_ec_dsm;
  float temp_min_c;
  float temp_max_c;
  float min_n_mg_kg;
  float min_p_mg_kg;
  float min_k_mg_kg;

  // Actuation & Watchdog Rules
  int   max_pump_runtime_sec;
  int   soak_delay_sec;
  bool  pulse_mode_enabled;
  int   pulse_on_sec;
  int   pulse_rest_sec;

  // Hardware Pins & Calibration
  int   moisture_adc_pin;
  int   relay_gpio_pin;
  int   fert_valve_pin;
  int   flow_sensor_pin;
  int   turbidity_pin;
  int   rs485_rx_pin;
  int   rs485_tx_pin;
  int   rs485_re_pin;
  int   rs485_de_pin;
  int   adc_dry;
  int   adc_wet;

  // Polling & Telemetry Cadences
  int   check_interval_sec;
  int   telemetry_interval_sec;
} config;

// ------------------------------------------------------------------------------
// 4. RUNTIME SYSTEM STATE & SENSORS
// ------------------------------------------------------------------------------
DHT dht(DEFAULT_DHT_PIN, DEFAULT_DHT_TYPE);
WebServer server(80);

// Actuator States
bool          isPumpOn              = false;
bool          isValveOn             = false;
unsigned long pumpStartTimeMs       = 0;
unsigned long valveStartTimeMs      = 0;
bool          safetyCutoutActive    = false;
unsigned long safetyCutoutTimeMs    = 0;
const unsigned long PUMP_COOLDOWN_MS   = 600000; // 10-min cooldown after pump safety cutoff
const unsigned long MAX_VALVE_PULSE_MS = 30000;  // 30s safety cap per fertigation pulse

// Analog + DHT11 Readings
float currentMoisture    = 0.0f; // Primary moisture (RS485 if online, else HW-103 ADC)
float hw103Moisture      = 0.0f;
float currentTemperature = 0.0f; // Air temp (DHT11)
float currentHumidity    = 0.0f; // Air RH (DHT11)
float currentVPD         = 0.0f;
float currentTurbidity   = 0.0f;

// NPK 7-in-1 RS485 Probe Readings
enum ProbeMapType { MAP_UNKNOWN = 0, MAP_CONTIGUOUS = 1, MAP_SCATTERED = 2 };
bool          npkProbeOnline     = false;
int           activeModbusBaud   = 4800;
ProbeMapType  activeModbusMap    = MAP_UNKNOWN;
uint8_t       modbusConsecFails  = 0;

float currentSoilMoisture = -1.0f;
float currentSoilTemp     = -1.0f;
float currentEcDsm        = -1.0f;
float currentPh           = -1.0f;
int   currentNitrogen     = -1;
int   currentPhosphorus   = -1;
int   currentPotassium    = -1;

// Edge AI Action State
int   lastActionCode     = 0;

// Water Flow Metering
volatile unsigned long flowPulseCount = 0;
unsigned long          lastFlowCalcMs = 0;
float                  flowRateLPM    = 0.0f;
float                  sessionVolumeL = 0.0f;
RTC_DATA_ATTR float    rtcTotalVolumeL = 0.0f;

// Loop Timers
unsigned long lastCheckMs      = 0;
unsigned long lastTelemetryMs  = 0;
unsigned long lastSchemaPollMs = 0;

String serialRxBuffer = "";

// ------------------------------------------------------------------------------
// 5. INTERRUPT SERVICE ROUTINE FOR FLOW SENSOR
// ------------------------------------------------------------------------------
void IRAM_ATTR onFlowPulse() {
  flowPulseCount++;
}

// ------------------------------------------------------------------------------
// 6. ACTUATOR & RELAY CONTROL (WITH FAILSAFE WATCHDOG)
// ------------------------------------------------------------------------------
void setValve(bool enable, const char* reason = "MANUAL") {
  if (enable && !isValveOn) {
    valveStartTimeMs = millis();
  }
  isValveOn = enable;
  int pin = config.fert_valve_pin;
  if (pin >= 0) {
    pinMode(pin, OUTPUT);
    digitalWrite(pin, RELAY_ACTIVE_LOW ? (enable ? LOW : HIGH) : (enable ? HIGH : LOW));
    Serial.printf("[Fertilizer Valve K2] %s (%s) | GPIO %d\n", enable ? "OPEN" : "CLOSED", reason, pin);
  } else {
    Serial.printf("[Fertilizer Advisory] %s (%s) | Virtual (single-relay GPIO 23 mode)\n",
                  enable ? "ACTIVE" : "OFF", reason);
  }
}

void setPump(bool enable, const char* reason = "MANUAL") {
  if (safetyCutoutActive && enable) {
    Serial.println("[Safety] Blocked pump start: safety lockout is currently ACTIVE.");
    return;
  }

  if (enable && !isPumpOn) {
    sessionVolumeL  = 0.0f;
    pumpStartTimeMs = millis();
    Serial.printf("[Pump K1] START (%s) | GPIO %d\n", reason, config.relay_gpio_pin);
  } else if (!enable && isPumpOn) {
    Serial.printf("[Pump K1] STOP (%s) | Session: %.3f L | Cumulative: %.3f L\n",
                  reason, sessionVolumeL, rtcTotalVolumeL);
  }

  isPumpOn = enable;
  digitalWrite(ONBOARD_LED_PIN, isPumpOn ? HIGH : LOW);
  digitalWrite(config.relay_gpio_pin, RELAY_ACTIVE_LOW ? (isPumpOn ? LOW : HIGH) : (isPumpOn ? HIGH : LOW));
}

// ------------------------------------------------------------------------------
// 7. ANALOG, DHT11 & FLOW SENSOR ROUTINES
// ------------------------------------------------------------------------------
float readHW103Moisture() {
  // HW-103 wired directly to 3.3V (no transistor power switch)
  long sum = 0;
  for (int i = 0; i < 4; i++) {
    sum += analogRead(config.moisture_adc_pin);
    delay(2);
  }
  int raw = (int)(sum / 4);
  float pct = (float)map(raw, config.adc_dry, config.adc_wet, 0, 100);
  return constrain(pct, 0.0f, 100.0f);
}

float calculateVPD(float tempC, float rh) {
  if (isnan(tempC) || isnan(rh) || rh <= 0.0f) return 0.0f;
  float svp = 0.61078f * exp((17.27f * tempC) / (tempC + 237.3f));
  float vpd = svp * (1.0f - (rh / 100.0f));
  return max(0.0f, vpd);
}

float readTurbidity() {
  int raw = analogRead(config.turbidity_pin);
  float v_adc = raw * (3.3f / 4095.0f);
  float v_sensor = v_adc / TURB_DIVIDER_RATIO;
  // Direct 3.3V scaling: 2.80V = clear (0 NTU), 1.60V = muddy (3000 NTU)
  float ntu = (TURB_V_CLEAR - v_sensor) * (3000.0f / (TURB_V_CLEAR - TURB_V_MUDDY));
  return constrain(ntu, 0.0f, 3000.0f);
}

void updateFlowMeasurements() {
  unsigned long now = millis();
  unsigned long elapsed = now - lastFlowCalcMs;
  if (elapsed >= 1000) {
    noInterrupts();
    unsigned long pulses = flowPulseCount;
    flowPulseCount = 0;
    interrupts();

    flowRateLPM = (float)pulses / (FLOW_K_FACTOR * (elapsed / 1000.0f));
    float litresThisPeriod = (flowRateLPM / 60.0f) * (elapsed / 1000.0f);
    if (isPumpOn) {
      sessionVolumeL  += litresThisPeriod;
      rtcTotalVolumeL += litresThisPeriod;
    }
    lastFlowCalcMs = now;
  }
}

// ------------------------------------------------------------------------------
// 8. RS485 MODBUS RTU DRIVER (AUTO-DETECT 4800/9600 BAUD + MAP A / MAP B)
// ------------------------------------------------------------------------------
uint16_t modbusCRC16(const uint8_t* buf, size_t len) {
  uint16_t crc = 0xFFFF;
  for (size_t i = 0; i < len; i++) {
    crc ^= buf[i];
    for (uint8_t b = 0; b < 8; b++) {
      if (crc & 0x0001) {
        crc >>= 1;
        crc ^= 0xA001;
      } else {
        crc >>= 1;
      }
    }
  }
  return crc;
}

bool modbusReadRegisters(uint16_t startReg, uint16_t count, uint16_t* outRegs) {
  if (count == 0 || count > 16) return false;

  uint8_t req[8];
  req[0] = MODBUS_SLAVE_ID;
  req[1] = 0x03;
  req[2] = (uint8_t)(startReg >> 8);
  req[3] = (uint8_t)(startReg & 0xFF);
  req[4] = (uint8_t)(count >> 8);
  req[5] = (uint8_t)(count & 0xFF);
  uint16_t crc = modbusCRC16(req, 6);
  req[6] = (uint8_t)(crc & 0xFF);
  req[7] = (uint8_t)(crc >> 8);

  while (RS485Serial.available()) RS485Serial.read();

  int rePin = config.rs485_re_pin > 0 ? config.rs485_re_pin : DEFAULT_RS485_RE_PIN;
  int dePin = config.rs485_de_pin > 0 ? config.rs485_de_pin : DEFAULT_RS485_DE_PIN;
  digitalWrite(rePin, HIGH);
  digitalWrite(dePin, HIGH);
  delayMicroseconds(80);
  RS485Serial.write(req, 8);
  RS485Serial.flush();
  delayMicroseconds(80);
  digitalWrite(dePin, LOW);
  digitalWrite(rePin, LOW);

  const size_t expectedLen = 5 + (count * 2);
  uint8_t resp[40];
  size_t idx = 0;
  unsigned long t0 = millis();
  while (idx < expectedLen && (millis() - t0) < MODBUS_TIMEOUT_MS) {
    if (RS485Serial.available()) {
      resp[idx++] = (uint8_t)RS485Serial.read();
    } else {
      delay(2);
    }
  }

  if (idx < expectedLen) return false;
  if (resp[0] != MODBUS_SLAVE_ID || resp[1] != 0x03 || resp[2] != (uint8_t)(count * 2)) {
    return false;
  }

  uint16_t rxCRC = (uint16_t)resp[expectedLen - 2] | ((uint16_t)resp[expectedLen - 1] << 8);
  if (rxCRC != modbusCRC16(resp, expectedLen - 2)) {
    return false;
  }

  for (uint16_t i = 0; i < count; i++) {
    outRegs[i] = ((uint16_t)resp[3 + i * 2] << 8) | (uint16_t)resp[4 + i * 2];
  }
  return true;
}

void beginRS485AtBaud(int baud) {
  int rxPin = config.rs485_rx_pin > 0 ? config.rs485_rx_pin : DEFAULT_RS485_RX_PIN;
  int txPin = config.rs485_tx_pin > 0 ? config.rs485_tx_pin : DEFAULT_RS485_TX_PIN;
  int rePin = config.rs485_re_pin > 0 ? config.rs485_re_pin : DEFAULT_RS485_RE_PIN;
  int dePin = config.rs485_de_pin > 0 ? config.rs485_de_pin : DEFAULT_RS485_DE_PIN;
  pinMode(rePin, OUTPUT);
  pinMode(dePin, OUTPUT);
  digitalWrite(rePin, LOW);
  digitalWrite(dePin, LOW);
  RS485Serial.end();
  RS485Serial.begin(baud, SERIAL_8N1, rxPin, txPin);
  delay(30);
}

bool probeRS485Configuration() {
  const int bauds[2] = {4800, 9600};
  uint16_t regs[7];

  for (int b = 0; b < 2; b++) {
    beginRS485AtBaud(bauds[b]);

    // Try Map B: Contiguous 0x0000..0x0006 (7 registers)
    if (modbusReadRegisters(0x0000, 7, regs)) {
      float phTest = regs[3] / 10.0f;
      if (regs[0] <= 1000 && phTest <= 14.0f) {
        activeModbusBaud = bauds[b];
        activeModbusMap = MAP_CONTIGUOUS;
        prefs.putInt("rs485_baud", activeModbusBaud);
        prefs.putInt("rs485_map", (int)activeModbusMap);
        Serial.printf("[RS485] Detected Contiguous Map (0x0000-0x0006) @ %d bps\n", activeModbusBaud);
        return true;
      }
    }
    delay(40);

    // Try Map A: Scattered JXBS-3001 (NPK at 0x001E..0x0020)
    if (modbusReadRegisters(0x001E, 3, regs)) {
      activeModbusBaud = bauds[b];
      activeModbusMap = MAP_SCATTERED;
      prefs.putInt("rs485_baud", activeModbusBaud);
      prefs.putInt("rs485_map", (int)activeModbusMap);
      Serial.printf("[RS485] Detected Scattered JXBS Map (0x001E-0x0020) @ %d bps\n", activeModbusBaud);
      return true;
    }
    delay(40);
  }

  return false;
}

bool readNPK7in1Probe() {
  if (activeModbusMap == MAP_UNKNOWN) {
    if (!probeRS485Configuration()) {
      npkProbeOnline = false;
      return false;
    }
  }

  uint16_t regs[7];
  if (activeModbusMap == MAP_CONTIGUOUS) {
    if (!modbusReadRegisters(0x0000, 7, regs)) {
      modbusConsecFails++;
      if (modbusConsecFails >= 3) {
        activeModbusMap = MAP_UNKNOWN;
        npkProbeOnline = false;
      }
      return false;
    }
    modbusConsecFails = 0;
    npkProbeOnline = true;
    currentSoilMoisture = constrain(regs[0] / 10.0f, 0.0f, 100.0f);
    currentSoilTemp     = ((int16_t)regs[1]) / 10.0f;
    currentEcDsm        = regs[2] / 1000.0f; // uS/cm -> dS/m
    currentPh           = constrain((regs[3] > 140 ? regs[3] / 100.0f : regs[3] / 10.0f), 0.0f, 14.0f);
    currentNitrogen     = (int)regs[4];
    currentPhosphorus   = (int)regs[5];
    currentPotassium    = (int)regs[6];
    return true;
  }

  // MAP_SCATTERED (JXBS-3001 variant)
  uint16_t mt[2], phReg = 0, ecReg = 0, npk[3];
  bool okMT = modbusReadRegisters(0x0002, 2, mt) || modbusReadRegisters(0x0012, 2, mt);
  delay(25);
  bool okPh = modbusReadRegisters(0x0006, 1, &phReg);
  delay(25);
  bool okEc = modbusReadRegisters(0x0015, 1, &ecReg);
  delay(25);
  bool okNpk = modbusReadRegisters(0x001E, 3, npk);

  if (!(okMT && okNpk)) {
    modbusConsecFails++;
    if (modbusConsecFails >= 3) {
      activeModbusMap = MAP_UNKNOWN;
      npkProbeOnline = false;
    }
    return false;
  }

  modbusConsecFails = 0;
  npkProbeOnline = true;
  currentSoilMoisture = constrain(mt[0] / 10.0f, 0.0f, 100.0f);
  currentSoilTemp     = ((int16_t)mt[1]) / 10.0f;
  if (okEc) currentEcDsm = ecReg / 1000.0f;
  if (okPh) currentPh = constrain((phReg > 140 ? phReg / 100.0f : phReg / 10.0f), 0.0f, 14.0f);
  currentNitrogen   = (int)npk[0];
  currentPhosphorus = (int)npk[1];
  currentPotassium  = (int)npk[2];
  return true;
}

// ------------------------------------------------------------------------------
// 9. EDGE C-TREE DECISION MODEL (Smart-Agriculture 10K) & SAFETY WRAPPER
// ------------------------------------------------------------------------------
static int tree_classify(float ph, float temperature, float moisture, float ec) {
  (void)ph;
  if (ec <= 3.9000f) {
    if (temperature <= 27.8000f) {
      if (ec <= 3.5000f) return 0;
      if (moisture <= 68.8529f) return 2;
      return (moisture <= 70.0000f) ? 2 : 0;
    } else {
      if (ec <= 2.1000f) {
        if (moisture <= 68.4000f) return 1;
        return (moisture <= 70.0000f) ? 1 : 0;
      } else {
        if (moisture <= 69.6000f) return 2;
        return (moisture <= 70.0000f) ? 2 : 0;
      }
    }
  } else {
    if (moisture <= 70.8000f) {
      if (moisture <= 67.6000f) return 3;
      return (moisture <= 70.0000f) ? 3 : 0;
    }
    return 0;
  }
}

int safe_classify(float ph, float temp, float moist, float ecDsm) {
  if (ecDsm >= 8.0f) return 4; // Critical salinity reclamation
  if (!isfinite(ph) || ph < 0.0f || ph > 14.0f) return 0;
  if (!isfinite(ecDsm) || ecDsm < 0.0f || ecDsm > 25.0f) return 0;
  if (!isfinite(moist) || moist < 0.0f || moist > 100.0f) return 0;
  if (!isfinite(temp) || temp < -40.0f || temp > 80.0f) return 0;
  return tree_classify(ph, temp, moist, ecDsm);
}

const char* actionNameForCode(int code) {
  switch (code) {
    case 0: return "Maintain regular soil monitoring";
    case 1: return "Improve irrigation scheduling";
    case 2: return "Use salt-tolerant crops / soil amendment";
    case 3: return "Apply leaching and drainage control";
    case 4: return "Immediate reclamation / salinity control";
    default: return "STANDBY";
  }
}

// ------------------------------------------------------------------------------
// 10. DYNAMIC JSON SCHEMA PARSER & PERSISTENCE
// ------------------------------------------------------------------------------
bool applyDynamicJsonSchema(const String& jsonString) {
  StaticJsonDocument<2048> doc;
  DeserializationError err = deserializeJson(doc, jsonString);
  if (err) {
    Serial.printf("[SCHEMA-ERROR] JSON parse failed: %s\n", err.c_str());
    return false;
  }

  strlcpy(config.schema_version, doc["schema_version"] | "4.0.0", sizeof(config.schema_version));
  strlcpy(config.schema_checksum, doc["edge_operating"]["schema_checksum"] | doc["checksum"] | "CRC-INIT", sizeof(config.schema_checksum));
  strlcpy(config.device_id, doc["device_id"] | "esp32-01", sizeof(config.device_id));
  strlcpy(config.zone_id, doc["zone_id"] | "zone-01", sizeof(config.zone_id));
  strlcpy(config.crop_name, doc["crop_profile"]["crop_name"] | doc["crop"] | "Tomato", sizeof(config.crop_name));

  config.min_moisture_pct      = doc["thresholds"]["min_moisture_pct"]      | doc["min_moisture"]    | 25.0f;
  config.target_moisture_pct   = doc["thresholds"]["target_moisture_pct"]   | doc["target_moisture"] | 60.0f;
  config.critical_wilting_pct  = doc["thresholds"]["critical_wilting_pct"]  | 15.0f;
  config.saturation_cutoff_pct = doc["thresholds"]["saturation_cutoff_pct"] | 85.0f;
  config.max_ec_dsm            = doc["thresholds"]["max_ec_dsm"]            | 2.2f;
  config.temp_min_c            = doc["thresholds"]["temp_min_c"]            | 16.0f;
  config.temp_max_c            = doc["thresholds"]["temp_max_c"]            | 36.0f;
  config.min_n_mg_kg           = doc["thresholds"]["min_n_mg_kg"]           | 60.0f;
  config.min_p_mg_kg           = doc["thresholds"]["min_p_mg_kg"]           | 30.0f;
  config.min_k_mg_kg           = doc["thresholds"]["min_k_mg_kg"]           | 30.0f;

  config.max_pump_runtime_sec  = doc["actuation_rules"]["max_pump_runtime_sec"] | 180;
  config.soak_delay_sec        = doc["actuation_rules"]["soak_delay_sec"]       | 180;
  config.pulse_mode_enabled    = doc["actuation_rules"]["pulse_mode_enabled"]   | false;
  config.pulse_on_sec          = doc["actuation_rules"]["pulse_on_seconds"]     | 120;
  config.pulse_rest_sec        = doc["actuation_rules"]["pulse_rest_seconds"]    | 60;

  config.moisture_adc_pin      = doc["hardware_pins"]["moisture_adc_pin"]     | DEFAULT_SOIL_PIN;
  config.relay_gpio_pin        = doc["hardware_pins"]["pump_relay_pin"]       | doc["hardware_pins"]["relay_gpio_pin"] | DEFAULT_RELAY_PIN;
  config.fert_valve_pin        = doc["hardware_pins"]["fertilizer_valve_pin"] | DEFAULT_FERT_VALVE_PIN;
  config.flow_sensor_pin       = doc["hardware_pins"]["flow_sensor_pin"]      | DEFAULT_FLOW_PIN;
  config.turbidity_pin         = doc["hardware_pins"]["turbidity_pin"]        | DEFAULT_TURBIDITY_PIN;
  config.rs485_rx_pin          = doc["hardware_pins"]["rs485_rx_pin"]         | DEFAULT_RS485_RX_PIN;
  config.rs485_tx_pin          = doc["hardware_pins"]["rs485_tx_pin"]         | DEFAULT_RS485_TX_PIN;
  config.rs485_re_pin          = doc["hardware_pins"]["rs485_re_pin"]         | doc["hardware_pins"]["rs485_de_re_pin"] | DEFAULT_RS485_RE_PIN;
  config.rs485_de_pin          = doc["hardware_pins"]["rs485_de_pin"]         | DEFAULT_RS485_DE_PIN;
  config.adc_dry               = doc["hardware_pins"]["adc_dry_reading"]      | 3300;
  config.adc_wet               = doc["hardware_pins"]["adc_wet_reading"]      | 1400;

  config.check_interval_sec     = doc["edge_operating"]["check_interval_sec"]             | 10;
  config.telemetry_interval_sec = doc["edge_operating"]["telemetry_publish_interval_sec"] | 5;

  pinMode(ONBOARD_LED_PIN, OUTPUT);
  pinMode(config.relay_gpio_pin, OUTPUT);
  if (config.fert_valve_pin >= 0) pinMode(config.fert_valve_pin, OUTPUT);
  setPump(false, "INIT_APPLY");
  setValve(false, "INIT_APPLY");

  prefs.putString("saved_schema", jsonString);

  Serial.printf("[SCHEMA-APPLIED] Crop: %s | Moisture: %.1f%%->%.1f%% | NPK min: %.0f/%.0f/%.0f\n",
                config.crop_name, config.min_moisture_pct, config.target_moisture_pct,
                config.min_n_mg_kg, config.min_p_mg_kg, config.min_k_mg_kg);
  Serial.printf("{\"status\":\"ACK_APPLIED\",\"device\":\"%s\",\"crop\":\"%s\",\"checksum\":\"%s\"}\n",
                config.device_id, config.crop_name, config.schema_checksum);
  return true;
}

// ------------------------------------------------------------------------------
// 11. HTTP SCHEMA SYNC & TELEMETRY UPLOAD
// ------------------------------------------------------------------------------
void pollSchemaFeedFromApp() {
  if (WiFi.status() != WL_CONNECTED) return;
  HTTPClient http;
  http.begin(SCHEMA_FEED_URL);
  http.addHeader("X-ESP-TOKEN", ESP_DEVICE_SECRET);
  http.addHeader("Authorization", String("Bearer ") + DEVICE_TOKEN);
  http.addHeader("X-ESP-CHECKSUM", config.schema_checksum);
  http.setTimeout(3500);

  int httpCode = http.GET();
  if (httpCode == HTTP_CODE_OK) {
    applyDynamicJsonSchema(http.getString());
  } else if (httpCode <= 0) {
    Serial.printf("[SCHEMA-SYNC] Connection error: %s\n", http.errorToString(httpCode).c_str());
  } else {
    Serial.printf("[SCHEMA-SYNC] HTTP %d from %s\n", httpCode, SCHEMA_FEED_URL);
  }
  http.end();
}

void postTelemetryToWebsite() {
  if (WiFi.status() != WL_CONNECTED) {
    Serial.printf("[HTTP] Skipped POST - WiFi not connected (status=%d)\n", (int)WiFi.status());
    return;
  }

  HTTPClient http;
  String url = String(BACKEND_BASE_URL) + "/api/esp/telemetry";
  http.begin(url);
  http.addHeader("Content-Type", "application/json");
  http.addHeader("Authorization", String("Bearer ") + DEVICE_TOKEN);
  http.setTimeout(3000);

  String actionStr = npkProbeOnline
      ? String(actionNameForCode(lastActionCode))
      : (isPumpOn ? "HYSTERESIS_IRRIGATION_ON" : "STANDBY");
  if (safetyCutoutActive) actionStr = "SAFETY_CUTOUT_ENGAGED";

  String payload;
  payload.reserve(640);
  payload = "{";
  payload += "\"device_id\":\""      + String(config.device_id) + "\",";
  payload += "\"moisture\":"         + String(currentMoisture, 1) + ",";
  payload += "\"temperature\":"      + (isnan(currentTemperature) ? "null" : String(currentTemperature, 1)) + ",";
  payload += "\"humidity\":"         + (isnan(currentHumidity)    ? "null" : String(currentHumidity, 1))    + ",";
  if (npkProbeOnline) {
    payload += "\"soil_temperature\":" + String(currentSoilTemp, 1) + ",";
    if (currentPh >= 0.0f)    payload += "\"ph\":"         + String(currentPh, 2) + ",";
    if (currentEcDsm >= 0.0f) payload += "\"ec_dsm\":"     + String(currentEcDsm, 3) + ",";
    if (currentNitrogen >= 0) payload += "\"nitrogen\":"   + String(currentNitrogen) + ",";
    if (currentPhosphorus>=0) payload += "\"phosphorus\":" + String(currentPhosphorus) + ",";
    if (currentPotassium >=0) payload += "\"potassium\":"  + String(currentPotassium) + ",";
  }
  payload += "\"turbidity_ntu\":"    + String(currentTurbidity, 1) + ",";
  payload += "\"flow_rate_lpm\":"    + String(flowRateLPM, 2) + ",";
  payload += "\"session_volume_L\":" + String(sessionVolumeL, 3) + ",";
  payload += "\"total_volume_L\":"   + String(rtcTotalVolumeL, 3) + ",";
  payload += "\"action\":"           + String(lastActionCode) + ",";
  payload += "\"action_name\":\""    + actionStr + "\",";
  payload += "\"pump\":"             + String(isPumpOn ? "true" : "false") + ",";
  payload += "\"fertilizer\":"       + String(isValveOn ? "true" : "false");
  payload += "}";

  int code = http.POST(payload);
  if (code == HTTP_CODE_OK || code == 201) {
    String response = http.getString();
    Serial.printf("[HTTP] POST %s -> HTTP %d OK\n", url.c_str(), code);
    if (response.indexOf("\"pump_override\":true") >= 0) {
      setPump(true, "REMOTE_WIFI_AGENT");
    } else if (response.indexOf("\"pump_override\":false") >= 0) {
      setPump(false, "REMOTE_WIFI_AGENT");
    }
    if (response.indexOf("\"fertilizer_override\":true") >= 0) {
      if (!npkProbeOnline || currentEcDsm < config.max_ec_dsm) {
        setValve(true, "REMOTE_WIFI_OPEN");
      } else {
        Serial.println("[Safety] Remote valve open rejected by EC salinity interlock.");
      }
    } else if (response.indexOf("\"fertilizer_override\":false") >= 0) {
      setValve(false, "REMOTE_WIFI_CLOSE");
    }
    if (response.indexOf("\"schema_changed\":true") >= 0) {
      pollSchemaFeedFromApp();
    } else if (response.indexOf("\"crop_profile\"") >= 0 || response.indexOf("\"thresholds\"") >= 0) {
      applyDynamicJsonSchema(response);
    }
  } else if (code > 0) {
    Serial.printf("[HTTP] POST %s -> HTTP %d: %s\n", url.c_str(), code, http.getString().c_str());
  } else {
    Serial.printf("[HTTP] POST %s failed (%d): %s\n", url.c_str(), code, http.errorToString(code).c_str());
  }
  http.end();
}

// ------------------------------------------------------------------------------
// 12. LOCAL WEB SERVER (Direct Browser Access at http://<ESP32_IP>/)
// ------------------------------------------------------------------------------
void handleLocalDashboard() {
  String npkHtml = npkProbeOnline
      ? ("<div class='card'><div>NPK 7-in-1 (RS485)</div>"
         "<div class='v'>" + String(currentNitrogen) + " / " + String(currentPhosphorus) + " / " + String(currentPotassium) + " mg/kg</div>"
         "<div>pH " + String(currentPh, 1) + " | EC " + String(currentEcDsm, 2) + " dS/m | SoilT " + String(currentSoilTemp, 1) + "&deg;C</div></div>")
      : "<div class='card'><div>NPK 7-in-1</div><div class='v' style='color:#f59e0b'>Probing RS485...</div></div>";

  String html = "<!DOCTYPE html><html><head><meta charset='utf-8'>"
                "<meta name='viewport' content='width=device-width,initial-scale=1'>"
                "<title>SoilEdge Node</title>"
                "<style>body{background:#0b1320;color:#e2e8f0;font-family:sans-serif;padding:20px;text-align:center}"
                ".card{background:#132238;border:1px solid #1e3a5f;border-radius:12px;padding:16px;margin:12px auto;max-width:400px}"
                ".v{font-size:24px;font-weight:bold;color:#38bdf8}.btn{padding:10px 20px;border-radius:8px;border:none;cursor:pointer;font-weight:bold}"
                ".on{background:#10b981;color:#fff}.off{background:#ef4444;color:#fff}</style></head><body>"
                "<h2>🌿 " + String(config.crop_name) + " Node (" + String(config.device_id) + ")</h2>"
                "<div class='card'><div>Soil Moisture</div><div class='v'>" + String(currentMoisture, 1) + "%</div>"
                "<div>HW-103: " + String(hw103Moisture, 1) + "% | Target: " + String(config.min_moisture_pct, 0) + "%-" + String(config.target_moisture_pct, 0) + "%</div></div>"
                + npkHtml +
                "<div class='card'><div>Air Climate (DHT11)</div><div class='v'>" + String(currentTemperature, 1) + "&deg;C | " + String(currentHumidity, 1) + "% RH</div></div>"
                "<div class='card'><div>Water Flow &amp; Volume</div><div class='v'>" + String(flowRateLPM, 2) + " L/m</div>"
                "<div>Session: " + String(sessionVolumeL, 3) + " L | Total: " + String(rtcTotalVolumeL, 2) + " L | Turb: " + String(currentTurbidity, 0) + " NTU</div></div>"
                "<div class='card'><div>K1 Pump / K2 Fert Valve</div><div class='v' style='color:" + (isPumpOn ? "#10b981" : "#64748b") + "'>"
                + (isPumpOn ? "PUMP ON" : "PUMP IDLE") + " | " + (isValveOn ? "FERT OPEN" : "FERT CLOSED") + "</div><br>"
                "<a href='/pump?state=toggle'><button class='btn " + (isPumpOn ? "off'>STOP PUMP" : "on'>START PUMP") + "</button></a></div>"
                "</body></html>";
  server.send(200, "text/html", html);
}

void handleLocalDataApi() {
  String j = "{";
  j += "\"device\":\""          + String(config.device_id) + "\",";
  j += "\"crop\":\""            + String(config.crop_name) + "\",";
  j += "\"moisture\":"          + String(currentMoisture, 1) + ",";
  j += "\"hw103_moisture\":"    + String(hw103Moisture, 1) + ",";
  j += "\"temp\":"              + String(currentTemperature, 1) + ",";
  j += "\"humidity\":"          + String(currentHumidity, 1) + ",";
  j += "\"vpd\":"               + String(currentVPD, 2) + ",";
  j += "\"turbidity_ntu\":"     + String(currentTurbidity, 1) + ",";
  j += "\"flow_lpm\":"          + String(flowRateLPM, 2) + ",";
  j += "\"session_L\":"         + String(sessionVolumeL, 3) + ",";
  j += "\"total_L\":"           + String(rtcTotalVolumeL, 3) + ",";
  j += "\"npk_online\":"        + String(npkProbeOnline ? "true" : "false") + ",";
  j += "\"soil_temp\":"         + (npkProbeOnline ? String(currentSoilTemp, 1) : "null") + ",";
  j += "\"ph\":"                + (npkProbeOnline && currentPh >= 0 ? String(currentPh, 2) : "null") + ",";
  j += "\"ec_dsm\":"            + (npkProbeOnline && currentEcDsm >= 0 ? String(currentEcDsm, 3) : "null") + ",";
  j += "\"nitrogen\":"          + (npkProbeOnline && currentNitrogen >= 0 ? String(currentNitrogen) : "null") + ",";
  j += "\"phosphorus\":"        + (npkProbeOnline && currentPhosphorus >= 0 ? String(currentPhosphorus) : "null") + ",";
  j += "\"potassium\":"         + (npkProbeOnline && currentPotassium >= 0 ? String(currentPotassium) : "null") + ",";
  j += "\"action\":"            + String(lastActionCode) + ",";
  j += "\"pump\":"              + String(isPumpOn ? "true" : "false") + ",";
  j += "\"fertilizer\":"        + String(isValveOn ? "true" : "false") + ",";
  j += "\"checksum\":\""        + String(config.schema_checksum) + "\"";
  j += "}";
  server.sendHeader("Access-Control-Allow-Origin", "*");
  server.send(200, "application/json", j);
}

void handleSetCrop() {
  server.sendHeader("Access-Control-Allow-Origin", "*");
  server.sendHeader("Access-Control-Allow-Methods", "GET, POST, OPTIONS");
  server.sendHeader("Access-Control-Allow-Headers", "Content-Type");

  String cropName = "";
  if (server.hasArg("crop")) cropName = server.arg("crop");
  else if (server.hasArg("name")) cropName = server.arg("name");
  else if (server.hasArg("plain")) {
    StaticJsonDocument<256> doc;
    if (deserializeJson(doc, server.arg("plain")) == DeserializationError::Ok) {
      if (doc.containsKey("crop")) cropName = doc["crop"].as<String>();
      else if (doc.containsKey("crop_name")) cropName = doc["crop_name"].as<String>();
    }
  }

  if (cropName.length() == 0) {
    server.send(400, "application/json", "{\"status\":\"error\",\"message\":\"Missing crop parameter\"}");
    return;
  }

  cropName.trim();
  String lower = cropName;
  lower.toLowerCase();

  float minM = 25.0f, targetM = 60.0f, maxEc = 2.5f;
  float minN = 60.0f, minP = 30.0f, minK = 30.0f;
  int maxRun = 180;

  if (lower.indexOf("tomato") >= 0) {
    minM = 28.0f; targetM = 65.0f; maxRun = 180; maxEc = 2.5f; minN = 70; minP = 40; minK = 40;
  } else if (lower.indexOf("wheat") >= 0) {
    minM = 22.0f; targetM = 50.0f; maxRun = 240; maxEc = 4.0f; minN = 70; minP = 35; minK = 25;
  } else if (lower.indexOf("rice") >= 0 || lower.indexOf("paddy") >= 0) {
    minM = 50.0f; targetM = 85.0f; maxRun = 360; maxEc = 3.0f; minN = 60; minP = 30; minK = 30;
  } else if (lower.indexOf("cotton") >= 0) {
    minM = 20.0f; targetM = 45.0f; maxRun = 180; maxEc = 5.0f; minN = 80; minP = 30; minK = 15;
  } else if (lower.indexOf("sugarcane") >= 0) {
    minM = 35.0f; targetM = 70.0f; maxRun = 300; maxEc = 3.5f; minN = 90; minP = 40; minK = 50;
  } else if (lower.indexOf("maize") >= 0 || lower.indexOf("corn") >= 0) {
    minM = 25.0f; targetM = 60.0f; maxRun = 200; maxEc = 3.2f; minN = 65; minP = 30; minK = 20;
  } else if (lower.indexOf("potato") >= 0) {
    minM = 30.0f; targetM = 65.0f; maxRun = 180; maxEc = 2.2f; minN = 80; minP = 45; minK = 55;
  } else if (lower.indexOf("chilli") >= 0) {
    minM = 25.0f; targetM = 60.0f; maxRun = 180; maxEc = 2.5f; minN = 70; minP = 35; minK = 35;
  } else if (lower.indexOf("onion") >= 0) {
    minM = 28.0f; targetM = 60.0f; maxRun = 180; maxEc = 2.0f; minN = 65; minP = 35; minK = 40;
  } else if (lower.indexOf("chickpea") >= 0 || lower.indexOf("chana") >= 0) {
    minM = 20.0f; targetM = 45.0f; maxRun = 150; maxEc = 2.5f; minN = 25; minP = 40; minK = 25;
  } else if (lower.indexOf("mustard") >= 0) {
    minM = 20.0f; targetM = 45.0f; maxRun = 180; maxEc = 3.5f; minN = 55; minP = 30; minK = 25;
  } else if (lower.indexOf("groundnut") >= 0) {
    minM = 22.0f; targetM = 50.0f; maxRun = 180; maxEc = 2.8f; minN = 25; minP = 40; minK = 35;
  } else if (lower.indexOf("soybean") >= 0) {
    minM = 25.0f; targetM = 55.0f; maxRun = 180; maxEc = 3.0f; minN = 30; minP = 45; minK = 30;
  } else if (lower.indexOf("banana") >= 0) {
    minM = 35.0f; targetM = 70.0f; maxRun = 240; maxEc = 2.2f; minN = 90; minP = 45; minK = 60;
  } else if (lower.indexOf("mango") >= 0) {
    minM = 22.0f; targetM = 50.0f; maxRun = 240; maxEc = 2.5f; minN = 50; minP = 30; minK = 40;
  } else if (lower.indexOf("grapes") >= 0) {
    minM = 25.0f; targetM = 55.0f; maxRun = 180; maxEc = 2.0f; minN = 55; minP = 40; minK = 60;
  }

  strlcpy(config.crop_name, cropName.c_str(), sizeof(config.crop_name));
  config.min_moisture_pct = minM;
  config.target_moisture_pct = targetM;
  config.max_pump_runtime_sec = maxRun;
  config.max_ec_dsm = maxEc;
  config.min_n_mg_kg = minN;
  config.min_p_mg_kg = minP;
  config.min_k_mg_kg = minK;

  server.send(200, "application/json", "{\"status\":\"success\",\"crop\":\"" + cropName + "\"}");
}

void handlePumpToggle() {
  setPump(!isPumpOn, "LOCAL_WEB_TOGGLE");
  server.sendHeader("Location", "/");
  server.send(303);
}

void emitTelemetrySerial() {
  Serial.printf(
    "[Telemetry] M=%.1f%%  T=%.1fC  RH=%.1f%%  Turb=%.0f NTU  Flow=%.2f L/m  Sess=%.3f L  Total=%.3f L  SoilT=%.1fC  pH=%.2f  EC=%.2f  N=%d  P=%d  K=%d  Pump=%s  Fert=%s\n",
    currentMoisture,
    currentTemperature,
    currentHumidity,
    currentTurbidity,
    flowRateLPM,
    sessionVolumeL,
    rtcTotalVolumeL,
    npkProbeOnline ? currentSoilTemp : -1.0f,
    npkProbeOnline ? currentPh : -1.0f,
    npkProbeOnline ? currentEcDsm : -1.0f,
    npkProbeOnline ? currentNitrogen : -1,
    npkProbeOnline ? currentPhosphorus : -1,
    npkProbeOnline ? currentPotassium : -1,
    isPumpOn ? "ON" : "OFF",
    isValveOn ? "ON" : "OFF"
  );
  if (isnan(currentTemperature) || isnan(currentHumidity)) {
    Serial.println("[DHT11] Temp/Humidity is NaN -> Check GPIO 4 (DATA), 3.3V VCC, GND, and pin order.");
  }
}

// ------------------------------------------------------------------------------
// 13. COMMAND PARSER FOR USB / WEB SERIAL
// ------------------------------------------------------------------------------
void parseSerialCommand(String cmd) {
  cmd.trim();
  if (cmd.length() == 0) return;

  if (cmd == "PING_SYNC") {
    Serial.printf("SYNC_HELLO:{\"device_id\":\"%s\",\"schema_checksum\":\"%s\",\"crop\":\"%s\"}\n",
                  config.device_id, config.schema_checksum, config.crop_name);
  } else if (cmd.startsWith("FEED_SCHEMA:")) {
    applyDynamicJsonSchema(cmd.substring(12));
  } else if (cmd.startsWith("{") && cmd.endsWith("}")) {
    applyDynamicJsonSchema(cmd);
  } else if (cmd.equalsIgnoreCase("VALVE:ON") || cmd.equalsIgnoreCase("FERT:ON")) {
    setValve(true, "SERIAL_COMMAND");
  } else if (cmd.equalsIgnoreCase("VALVE:OFF") || cmd.equalsIgnoreCase("FERT:OFF")) {
    setValve(false, "SERIAL_COMMAND");
  } else if (cmd.equalsIgnoreCase("PUMP:ON") || cmd.equalsIgnoreCase("MOTOR:ON")) {
    setPump(true, "SERIAL_COMMAND");
  } else if (cmd.equalsIgnoreCase("PUMP:OFF") || cmd.equalsIgnoreCase("MOTOR:OFF")) {
    setPump(false, "SERIAL_COMMAND");
  } else if (cmd.equalsIgnoreCase("PROBE:REPROBE")) {
    activeModbusMap = MAP_UNKNOWN;
    probeRS485Configuration();
  } else if (cmd.equalsIgnoreCase("STATUS")) {
    emitTelemetrySerial();
  }
}

// ------------------------------------------------------------------------------
// 14. SETUP
// ------------------------------------------------------------------------------
void setup() {
  Serial.begin(115200);
  delay(800);
  Serial.println("\n[SOIL-EDGE] Booting Unified Smart Edge Node (NPK 7-in-1 + C-Tree)...");
  Serial.flush();

  prefs.begin("soiledge", false);
  String cachedSchema = prefs.getString("saved_schema", "");
  if (cachedSchema.length() > 0) {
    applyDynamicJsonSchema(cachedSchema);
  } else {
    applyDynamicJsonSchema("{\"device_id\":\"esp32-01\",\"crop_profile\":{\"crop_name\":\"Tomato\"},"
                           "\"thresholds\":{\"min_moisture_pct\":25.0,\"target_moisture_pct\":60.0}}");
  }

  // Restore saved RS485 baud/map if present, then probe if unknown
  int savedBaud = prefs.getInt("rs485_baud", 0);
  int savedMap  = prefs.getInt("rs485_map", (int)MAP_UNKNOWN);
  if (savedBaud > 0 && savedMap != (int)MAP_UNKNOWN) {
    activeModbusBaud = savedBaud;
    activeModbusMap = (ProbeMapType)savedMap;
    beginRS485AtBaud(activeModbusBaud);
    Serial.printf("[RS485] Restored NVS profile: map=%d @ %d bps\n", savedMap, savedBaud);
  } else {
    probeRS485Configuration();
  }

  dht.begin();
  pinMode(ONBOARD_LED_PIN, OUTPUT);
  digitalWrite(ONBOARD_LED_PIN, LOW);
  if (config.fert_valve_pin >= 0) {
    pinMode(config.fert_valve_pin, OUTPUT);
    digitalWrite(config.fert_valve_pin, RELAY_ACTIVE_LOW ? HIGH : LOW);
  }
  pinMode(config.flow_sensor_pin, INPUT_PULLUP);
  attachInterrupt(digitalPinToInterrupt(config.flow_sensor_pin), onFlowPulse, FALLING);
  lastFlowCalcMs = millis();

  Serial.printf("SYNC_HELLO:{\"device_id\":\"%s\",\"schema_checksum\":\"%s\",\"crop\":\"%s\"}\n",
                config.device_id, config.schema_checksum, config.crop_name);

  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  Serial.print("[WIFI] Connecting");
  int attempts = 0;
  while (WiFi.status() != WL_CONNECTED && attempts < 15) {
    delay(400);
    Serial.print(".");
    attempts++;
  }

  if (WiFi.status() == WL_CONNECTED) {
    Serial.printf("\n[WIFI] Connected! IP: %s\n", WiFi.localIP().toString().c_str());
    server.on("/", handleLocalDashboard);
    server.on("/data", handleLocalDataApi);
    server.on("/pump", handlePumpToggle);
    server.on("/crop", HTTP_ANY, handleSetCrop);
    server.on("/setcrop", HTTP_ANY, handleSetCrop);
    server.begin();
    pollSchemaFeedFromApp();
  } else {
    Serial.printf("\n[WIFI-FALLBACK] WiFi connect failed (status=%d, SSID=%s). Operating in autonomous edge mode.\n",
                  (int)WiFi.status(), WIFI_SSID);
  }
}

// ------------------------------------------------------------------------------
// 15. MAIN LOOP
// ------------------------------------------------------------------------------
void loop() {
  unsigned long now = millis();
  server.handleClient();
  updateFlowMeasurements();

  // 1. Incoming USB / Web Serial commands
  while (Serial.available() > 0) {
    char c = (char)Serial.read();
    if (c == '\n' || c == '\r') {
      if (serialRxBuffer.length() > 0) {
        parseSerialCommand(serialRxBuffer);
        serialRxBuffer = "";
      }
    } else if (serialRxBuffer.length() < 512) {
      serialRxBuffer += c;
    }
  }

  // 2. Periodic Sensor Sampling & Edge AI Decision Loop
  if (now - lastCheckMs >= (unsigned long)(config.check_interval_sec * 1000)) {
    lastCheckMs = now;

    hw103Moisture      = readHW103Moisture();
    currentTemperature = dht.readTemperature();
    currentHumidity    = dht.readHumidity();
    currentVPD         = calculateVPD(currentTemperature, currentHumidity);
    currentTurbidity   = readTurbidity();

    bool gotProbe = readNPK7in1Probe();
    currentMoisture = (gotProbe && currentSoilMoisture >= 0.0f) ? currentSoilMoisture : hw103Moisture;

    // Release pump cooldown after 10 min
    if (safetyCutoutActive && (now - safetyCutoutTimeMs >= PUMP_COOLDOWN_MS)) {
      safetyCutoutActive = false;
      Serial.println("[Safety] 10-minute cooldown expired. Pump safety lock released.");
    }

    // Fertigation valve pulse safety cutoff (max 30s continuous)
    if (isValveOn && (now - valveStartTimeMs >= MAX_VALVE_PULSE_MS)) {
      setValve(false, "VALVE_PULSE_CAP");
    }

    if (!safetyCutoutActive) {
      if (gotProbe && currentPh >= 0.0f && currentEcDsm >= 0.0f) {
        // Re-enabled 4-feature Edge CART Decision Tree (model_tree.c)
        float tForModel = currentSoilTemp > -40.0f ? currentSoilTemp : (isnan(currentTemperature) ? 25.0f : currentTemperature);
        lastActionCode = safe_classify(currentPh, tForModel, currentMoisture, currentEcDsm);

        // Pump control from C-tree + moisture hysteresis
        if (lastActionCode == 1 || lastActionCode == 3 || lastActionCode == 4 || currentMoisture < config.min_moisture_pct) {
          if (!isPumpOn) setPump(true, actionNameForCode(lastActionCode));
        } else if (isPumpOn && currentMoisture >= config.target_moisture_pct && lastActionCode == 0) {
          setPump(false, "TARGET_MOISTURE_REACHED");
        }

        // NPK-gated K2 Fertilizer Valve control
        bool safeSoil = (currentEcDsm < config.max_ec_dsm)
                        && (currentPh >= 5.8f && currentPh <= 7.8f)
                        && (currentMoisture >= 18.0f && currentMoisture <= 45.0f);
        bool npkDeficient = (currentNitrogen >= 0 && currentNitrogen < (int)(0.80f * config.min_n_mg_kg))
                         || (currentPhosphorus >= 0 && currentPhosphorus < (int)(0.80f * config.min_p_mg_kg))
                         || (currentPotassium >= 0 && currentPotassium < (int)(0.80f * config.min_k_mg_kg));
        if (lastActionCode == 0 && safeSoil && npkDeficient && !isValveOn) {
          setValve(true, "NPK_DEFICIT_FERTIGATION");
        } else if ((lastActionCode != 0 || !safeSoil || !npkDeficient) && isValveOn) {
          setValve(false, "FERTIGATION_CONDITIONS_CLEARED");
        }
      } else {
        // Fallback: Hysteresis Irrigation when RS485 probe is absent
        lastActionCode = 0;
        if (currentMoisture < config.min_moisture_pct && !isPumpOn) {
          setPump(true, "SOIL_BELOW_MIN_THRESHOLD");
        } else if (currentMoisture >= config.target_moisture_pct && isPumpOn) {
          setPump(false, "TARGET_MOISTURE_REACHED");
        }
        if (isValveOn) setValve(false, "PROBE_OFFLINE_SAFETY");
      }

      // Pump max runtime watchdog
      if (isPumpOn && ((now - pumpStartTimeMs) / 1000 >= (unsigned long)config.max_pump_runtime_sec)) {
        setPump(false, "WATCHDOG_MAX_RUNTIME_EXCEEDED");
        safetyCutoutActive = true;
        safetyCutoutTimeMs = now;
      }
    }
  }

  // 3. Periodic Telemetry Stream
  if (now - lastTelemetryMs >= (unsigned long)(config.telemetry_interval_sec * 1000)) {
    lastTelemetryMs = now;
    emitTelemetrySerial();

    Serial.printf("{\"device\":\"%s\",\"crop\":\"%s\",\"moisture\":%.1f,\"ph\":%.2f,\"ec_dsm\":%.2f,\"n\":%d,\"p\":%d,\"k\":%d,\"pump\":%s,\"fertilizer\":%s}\n",
                  config.device_id, config.crop_name, currentMoisture,
                  npkProbeOnline ? currentPh : -1.0f,
                  npkProbeOnline ? currentEcDsm : -1.0f,
                  npkProbeOnline ? currentNitrogen : -1,
                  npkProbeOnline ? currentPhosphorus : -1,
                  npkProbeOnline ? currentPotassium : -1,
                  isPumpOn ? "true" : "false",
                  isValveOn ? "true" : "false");

    postTelemetryToWebsite();
  }

  // 4. Periodic Cloud Schema Polling (Every 60s)
  if (now - lastSchemaPollMs >= 60000) {
    lastSchemaPollMs = now;
    pollSchemaFeedFromApp();
  }

  delay(10);
}
