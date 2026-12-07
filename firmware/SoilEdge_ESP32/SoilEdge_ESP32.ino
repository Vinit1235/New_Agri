/* =============================================================================
 * SoilEdge Field Node — ESP32 Firmware (NPK 7-in-1 RS485 + Schematic Pin Map)
 * =============================================================================
 * HARDWARE WIRING:
 *   - 7-in-1 NPK RS485 -> MAX485 (3.3V):
 *       RO -> GPIO 16 (RX2), DI -> GPIO 17 (TX2), RE -> GPIO 18, DE -> GPIO 19
 *   - HW-103 Moisture Analog (3.3V, no switch) -> GPIO 35 (fallback if probe offline)
 *   - DHT11 Temp + Humidity (3.3V, 10k pull-up) -> GPIO 4
 *   - Relay IN1 (K1 Pump, active-LOW)             -> GPIO 23
 *   - Relay IN2 (K2 Fertilizer Valve, active-LOW) -> GPIO 22
 *
 * LIBRARIES NEEDED (Tools -> Manage Libraries):
 *   - DHT sensor library by Adafruit
 *   - Adafruit Unified Sensor
 * =============================================================================
 */

#include <WiFi.h>
#include <HTTPClient.h>
#include <DHT.h>
#include <math.h>

// ===========================================================================
//  CHANGE THESE 5 LINES ONLY
// ===========================================================================
const char* WIFI_SSID     = "YOUR_WIFI_NAME";            // <-- CHANGE THIS
const char* WIFI_PASSWORD = "YOUR_WIFI_PASSWORD";        // <-- CHANGE THIS
const char* API_BASE      = "http://192.168.1.100:8000"; // <-- CHANGE THIS (your PC IP)
const char* DEVICE_TOKEN  = "paste-your-token-here";     // <-- CHANGE THIS
const char* DEVICE_ID     = "esp32-field-01";            // <-- CHANGE THIS (any name)
// ===========================================================================

// ---- GPIO Pin Map (matches hardware schematic) ----
#define DHT_PIN            4    // DHT11 data pin (10k pull-up to 3.3V)
#define MOISTURE_ADC_PIN   35   // HW-103 capacitive/resistive AO (GPIO 35, 3.3V, no switch)
#define RS485_RX_PIN       16   // MAX485 RO (RX2)
#define RS485_TX_PIN       17   // MAX485 DI (TX2)
#define RS485_RE_PIN       18   // MAX485 RE
#define RS485_DE_PIN       19   // MAX485 DE
#define PUMP_RELAY_PIN     23   // Single Relay IN: K1 Water pump (active-LOW, GPIO 23 ONLY)
#define FERT_RELAY_PIN     -1   // Disabled (-1 = single relay mode; advisory flag only)
#define RELAY_ACTIVE_LOW   true

#define MODBUS_SLAVE_ID    0x01
#define MODBUS_TIMEOUT_MS  350

DHT dht(DHT_PIN, DHT11);
HardwareSerial RS485Serial(2);

const unsigned long POLL_INTERVAL_MS = 10000UL; // 10s default polling
unsigned long last_poll = 0;

#define MOISTURE_DRY   3300
#define MOISTURE_WET   1400

enum ProbeMapType { MAP_UNKNOWN = 0, MAP_CONTIGUOUS = 1, MAP_SCATTERED = 2 };
int activeBaud = 4800;
ProbeMapType activeMap = MAP_UNKNOWN;
uint8_t modbusFails = 0;

struct SensorReading {
  float ph;
  float temperature;      // Air temp (DHT11)
  float humidity;         // Air RH (DHT11)
  float soil_temperature; // Soil temp (7-in-1)
  float moisture;         // Primary soil moisture (%)
  float ec_dsm;           // dS/m
  int   nitrogen;         // mg/kg
  int   phosphorus;       // mg/kg
  int   potassium;        // mg/kg
  bool  npk_online;
};

uint16_t modbusCRC16(const uint8_t* buf, size_t len) {
  uint16_t crc = 0xFFFF;
  for (size_t i = 0; i < len; i++) {
    crc ^= buf[i];
    for (uint8_t b = 0; b < 8; b++) {
      if (crc & 0x0001) { crc >>= 1; crc ^= 0xA001; }
      else crc >>= 1;
    }
  }
  return crc;
}

bool modbusReadRegisters(uint16_t startReg, uint16_t count, uint16_t* outRegs) {
  if (count == 0 || count > 16) return false;
  uint8_t req[8] = {
    MODBUS_SLAVE_ID, 0x03,
    (uint8_t)(startReg >> 8), (uint8_t)(startReg & 0xFF),
    (uint8_t)(count >> 8), (uint8_t)(count & 0xFF), 0, 0
  };
  uint16_t crc = modbusCRC16(req, 6);
  req[6] = (uint8_t)(crc & 0xFF);
  req[7] = (uint8_t)(crc >> 8);

  while (RS485Serial.available()) RS485Serial.read();
  digitalWrite(RS485_RE_PIN, HIGH);
  digitalWrite(RS485_DE_PIN, HIGH);
  delayMicroseconds(80);
  RS485Serial.write(req, 8);
  RS485Serial.flush();
  delayMicroseconds(80);
  digitalWrite(RS485_DE_PIN, LOW);
  digitalWrite(RS485_RE_PIN, LOW);

  const size_t expectedLen = 5 + (count * 2);
  uint8_t resp[40];
  size_t idx = 0;
  unsigned long t0 = millis();
  while (idx < expectedLen && (millis() - t0) < MODBUS_TIMEOUT_MS) {
    if (RS485Serial.available()) resp[idx++] = (uint8_t)RS485Serial.read();
    else delay(2);
  }
  if (idx < expectedLen || resp[0] != MODBUS_SLAVE_ID || resp[1] != 0x03 || resp[2] != (uint8_t)(count * 2)) return false;
  uint16_t rxCRC = (uint16_t)resp[expectedLen - 2] | ((uint16_t)resp[expectedLen - 1] << 8);
  if (rxCRC != modbusCRC16(resp, expectedLen - 2)) return false;

  for (uint16_t i = 0; i < count; i++) {
    outRegs[i] = ((uint16_t)resp[3 + i * 2] << 8) | (uint16_t)resp[4 + i * 2];
  }
  return true;
}

void beginRS485AtBaud(int baud) {
  pinMode(RS485_RE_PIN, OUTPUT);
  pinMode(RS485_DE_PIN, OUTPUT);
  digitalWrite(RS485_RE_PIN, LOW);
  digitalWrite(RS485_DE_PIN, LOW);
  RS485Serial.end();
  RS485Serial.begin(baud, SERIAL_8N1, RS485_RX_PIN, RS485_TX_PIN);
  delay(30);
}

bool probeRS485() {
  const int bauds[2] = {4800, 9600};
  uint16_t regs[7];
  for (int b = 0; b < 2; b++) {
    beginRS485AtBaud(bauds[b]);
    if (modbusReadRegisters(0x0000, 7, regs) && regs[0] <= 1000 && (regs[3] / 10.0f) <= 14.0f) {
      activeBaud = bauds[b];
      activeMap = MAP_CONTIGUOUS;
      Serial.printf("  [RS485] Contiguous map @ %d bps\n", activeBaud);
      return true;
    }
    delay(40);
    if (modbusReadRegisters(0x001E, 3, regs)) {
      activeBaud = bauds[b];
      activeMap = MAP_SCATTERED;
      Serial.printf("  [RS485] Scattered JXBS map @ %d bps\n", activeBaud);
      return true;
    }
    delay(40);
  }
  return false;
}

SensorReading readSensors() {
  SensorReading r;
  r.npk_online = false;
  r.ph = -1.0f;
  r.ec_dsm = -1.0f;
  r.soil_temperature = -1.0f;
  r.nitrogen = -1;
  r.phosphorus = -1;
  r.potassium = -1;

  r.temperature = dht.readTemperature();
  r.humidity = dht.readHumidity();
  if (isnan(r.temperature)) r.temperature = 25.0f;
  if (isnan(r.humidity)) r.humidity = 60.0f;

  int raw_hw = analogRead(MOISTURE_ADC_PIN);
  float hw_moisture = constrain((float)map(raw_hw, MOISTURE_DRY, MOISTURE_WET, 0, 100), 0.0f, 100.0f);
  r.moisture = hw_moisture;

  if (activeMap == MAP_UNKNOWN) probeRS485();

  uint16_t regs[7];
  if (activeMap == MAP_CONTIGUOUS) {
    if (modbusReadRegisters(0x0000, 7, regs)) {
      modbusFails = 0;
      r.npk_online = true;
      r.moisture = constrain(regs[0] / 10.0f, 0.0f, 100.0f);
      r.soil_temperature = ((int16_t)regs[1]) / 10.0f;
      r.ec_dsm = regs[2] / 1000.0f;
      r.ph = constrain((regs[3] > 140 ? regs[3] / 100.0f : regs[3] / 10.0f), 0.0f, 14.0f);
      r.nitrogen = (int)regs[4];
      r.phosphorus = (int)regs[5];
      r.potassium = (int)regs[6];
    } else if (++modbusFails >= 3) {
      activeMap = MAP_UNKNOWN;
    }
  } else if (activeMap == MAP_SCATTERED) {
    uint16_t mt[2], phReg = 0, ecReg = 0, npk[3];
    bool okMT = modbusReadRegisters(0x0002, 2, mt) || modbusReadRegisters(0x0012, 2, mt);
    delay(25);
    bool okPh = modbusReadRegisters(0x0006, 1, &phReg);
    delay(25);
    bool okEc = modbusReadRegisters(0x0015, 1, &ecReg);
    delay(25);
    bool okNpk = modbusReadRegisters(0x001E, 3, npk);
    if (okMT && okNpk) {
      modbusFails = 0;
      r.npk_online = true;
      r.moisture = constrain(mt[0] / 10.0f, 0.0f, 100.0f);
      r.soil_temperature = ((int16_t)mt[1]) / 10.0f;
      if (okEc) r.ec_dsm = ecReg / 1000.0f;
      if (okPh) r.ph = constrain((phReg > 140 ? phReg / 100.0f : phReg / 10.0f), 0.0f, 14.0f);
      r.nitrogen = (int)npk[0];
      r.phosphorus = (int)npk[1];
      r.potassium = (int)npk[2];
    } else if (++modbusFails >= 3) {
      activeMap = MAP_UNKNOWN;
    }
  }

  Serial.printf("  Sensors -> AirT:%.1fC RH:%.1f%% Moist:%.1f%% SoilT:%.1fC pH:%.2f EC:%.2f N:%d P:%d K:%d\n",
                r.temperature, r.humidity, r.moisture, r.soil_temperature, r.ph, r.ec_dsm,
                r.nitrogen, r.phosphorus, r.potassium);
  return r;
}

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

int safe_classify(float ph, float temperature, float moisture, float ec_dsm) {
  if (ec_dsm >= 8.0f) return 4;
  if (!isfinite(ph) || ph < 0.0f || ph > 14.0f) return 0;
  if (!isfinite(ec_dsm) || ec_dsm < 0.0f || ec_dsm > 25.0f) return 0;
  if (!isfinite(moisture) || moisture < 0.0f || moisture > 100.0f) return 0;
  if (!isfinite(temperature) || temperature < -40.0f || temperature > 80.0f) return 0;
  return tree_classify(ph, temperature, moisture, ec_dsm);
}

const char* action_name(int code) {
  switch (code) {
    case 0: return "Maintain regular soil monitoring";
    case 1: return "Improve irrigation scheduling";
    case 2: return "Use salt-tolerant crops / soil amendment";
    case 3: return "Apply leaching and drainage control";
    case 4: return "Immediate reclamation / salinity control";
    default: return "unknown";
  }
}

void writeRelay(int pin, bool on) {
  if (pin < 0) return;
  digitalWrite(pin, RELAY_ACTIVE_LOW ? (on ? LOW : HIGH) : (on ? HIGH : LOW));
}

void apply_action(int code, SensorReading& r, bool& pump_on, bool& fert_on) {
  pump_on = false;
  fert_on = false;

  if (!r.npk_online) {
    pump_on = (r.moisture < 25.0f);
  } else {
    switch (code) {
      case 0: {
        bool safe = (r.ec_dsm < 2.2f && r.ph >= 5.8f && r.ph <= 7.8f && r.moisture >= 18.0f && r.moisture <= 45.0f);
        bool npkLow = (r.nitrogen >= 0 && r.nitrogen < 60) || (r.phosphorus >= 0 && r.phosphorus < 30) || (r.potassium >= 0 && r.potassium < 30);
        fert_on = safe && npkLow;
        break;
      }
      case 1:
      case 3:
      case 4:
        pump_on = true;
        break;
      default:
        break;
    }
  }

  writeRelay(PUMP_RELAY_PIN, pump_on);
  writeRelay(FERT_RELAY_PIN, fert_on);

  Serial.printf("  Action -> [%d] %s | K1 Pump:%s K2 Fert:%s\n",
                code, action_name(code), pump_on ? "ON" : "OFF", fert_on ? "ON" : "OFF");
}

void post_telemetry(SensorReading& r, int code, bool pump, bool fert) {
  if (WiFi.status() != WL_CONNECTED) return;

  HTTPClient http;
  http.begin(String(API_BASE) + "/api/telemetry");
  http.addHeader("Content-Type", "application/json");
  http.addHeader("Authorization", String("Bearer ") + DEVICE_TOKEN);

  String body = "{";
  body += "\"device_id\":\"" + String(DEVICE_ID) + "\",";
  body += "\"moisture\":" + String(r.moisture, 2) + ",";
  body += "\"temperature\":" + String(r.temperature, 2) + ",";
  body += "\"humidity\":" + String(r.humidity, 2) + ",";
  if (r.npk_online) {
    body += "\"soil_temperature\":" + String(r.soil_temperature, 2) + ",";
    if (r.ph >= 0.0f) body += "\"ph\":" + String(r.ph, 2) + ",";
    if (r.ec_dsm >= 0.0f) body += "\"ec_dsm\":" + String(r.ec_dsm, 3) + ",";
    if (r.nitrogen >= 0) body += "\"nitrogen\":" + String(r.nitrogen) + ",";
    if (r.phosphorus >= 0) body += "\"phosphorus\":" + String(r.phosphorus) + ",";
    if (r.potassium >= 0) body += "\"potassium\":" + String(r.potassium) + ",";
  }
  body += "\"action\":" + String(code) + ",";
  body += "\"action_name\":\"" + String(action_name(code)) + "\",";
  body += "\"pump\":" + String(pump ? "true" : "false") + ",";
  body += "\"fertilizer\":" + String(fert ? "true" : "false");
  body += "}";

  int resp = http.POST(body);
  if (resp > 0) Serial.printf("  Upload -> HTTP %d\n", resp);
  else Serial.printf("  Upload -> FAILED (%s)\n", http.errorToString(resp).c_str());
  http.end();
}

void setup() {
  Serial.begin(115200);
  delay(500);

  pinMode(PUMP_RELAY_PIN, OUTPUT);
  if (FERT_RELAY_PIN >= 0) pinMode(FERT_RELAY_PIN, OUTPUT);
  writeRelay(PUMP_RELAY_PIN, false);
  writeRelay(FERT_RELAY_PIN, false);

  dht.begin();
  probeRS485();

  Serial.println("\n=== SoilEdge ESP32 (NPK 7-in-1 RS485) ===");
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  int tries = 0;
  while (WiFi.status() != WL_CONNECTED && tries < 20) {
    delay(400);
    Serial.print(".");
    tries++;
  }
  Serial.println(WiFi.status() == WL_CONNECTED ? "\n  WiFi connected!" : "\n  Offline mode.");
}

void loop() {
  unsigned long now = millis();
  if (now - last_poll < POLL_INTERVAL_MS) return;
  last_poll = now;

  SensorReading r = readSensors();
  float tForModel = r.npk_online ? r.soil_temperature : r.temperature;
  int action = r.npk_online ? safe_classify(r.ph, tForModel, r.moisture, r.ec_dsm) : (r.moisture < 25.0f ? 1 : 0);

  bool pump = false, fert = false;
  apply_action(action, r, pump, fert);
  post_telemetry(r, action, pump, fert);
}
