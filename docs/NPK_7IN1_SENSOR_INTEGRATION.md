# 🌱 NPK 7-in-1 Soil Sensor Integration Guide

## 📋 Overview

The **NPK 7-in-1 Soil Sensor** (JXCT/JXBS-3001) is a professional-grade RS485 Modbus RTU sensor that measures **seven critical soil parameters**:

1. **Moisture** (%) - Soil water content
2. **Temperature** (°C) - Soil temperature
3. **Electrical Conductivity (EC)** (µS/cm) - Salt/nutrient levels
4. **pH** - Soil acidity/alkalinity
5. **Nitrogen (N)** (mg/kg) - Primary nutrient for leaf growth
6. **Phosphorus (P)** (mg/kg) - Root and flower development
7. **Potassium (K)** (mg/kg) - Overall plant health and disease resistance

This is a **significant upgrade** from using multiple separate sensors!

---

## 🔌 Hardware Specifications

| Parameter | Specification |
|-----------|---------------|
| **Power Supply** | 5-30V DC (typically 5-12V) |
| **Power Consumption** | ≤0.15W |
| **Communication** | RS485 Modbus RTU |
| **Baud Rate** | 4800 or 9600 (default: 4800) |
| **Slave ID** | 0x01 (default, configurable) |
| **NPK Range** | 0-1999 mg/kg |
| **NPK Resolution** | 1 mg/kg |
| **NPK Accuracy** | ±2% FS |
| **EC Range** | 0-20000 µS/cm |
| **pH Range** | 3-9 pH |
| **Moisture Range** | 0-100% |
| **Temperature Range** | -40 to 80°C |
| **Response Time** | ≤1 second |
| **Protection** | IP68 (fully waterproof) |
| **Probe Material** | 316 Stainless Steel |
| **Cable Length** | 2 meters (default) |

---

## 🔌 Wiring Diagram

### Sensor Cable Pinout

The sensor has 4 wires:

| Wire Color | Function | Connection |
|------------|----------|------------|
| **Brown** | VCC (Power) | 5-12V DC power supply |
| **Black** | GND (Ground) | Common ground |
| **Yellow** | A (RS485+) | MAX485 Module A pin |
| **Blue** | B (RS485-) | MAX485 Module B pin |

### ESP32 to MAX485 Module Connection

```
┌─────────────────────────────────────────────────────────────┐
│                   NPK 7-in-1 SENSOR WIRING                  │
└─────────────────────────────────────────────────────────────┘

   ┌──────────────┐
   │  NPK Sensor  │
   │   (Probe)    │
   └───────┬──────┘
           │
      4-Wire Cable
           │
    ┌──────┴──────────────────┐
    │  Brown  → VCC (5-12V)   │───► External 5-12V Power Supply
    │  Black  → GND           │───► Common Ground
    │  Yellow → A (RS485+)    │───► MAX485 Module A
    │  Blue   → B (RS485-)    │───► MAX485 Module B
    └─────────────────────────┘


   ┌────────────────┐           ┌──────────────┐
   │  MAX485 Module │           │   ESP32      │
   ├────────────────┤           ├──────────────┤
   │ VCC     ───────┼───────────┼─► 5V         │
   │ GND     ───────┼───────────┼─► GND        │
   │ DI      ───────┼───────────┼─► GPIO 17 TX2│
   │ RO      ───────┼───────────┼─► GPIO 16 RX2│
   │ DE      ───────┼───────────┼─► GPIO 4     │
   │ RE      ───────┼───────────┼─► GPIO 4     │
   │ A       ───────┼◄──Yellow──┼─  Sensor     │
   │ B       ───────┼◄──Blue────┼─  Sensor     │
   └────────────────┘           └──────────────┘

IMPORTANT: 
- DE and RE pins are tied together and connected to GPIO 4
- Use ESP32's Hardware Serial2 (GPIO16/17) for better reliability
- Ensure common ground between ESP32, MAX485, and sensor power supply
```

### Pin Summary (Unified Hardware Schematic)

> **Note:** On `SoilEdge_Unified_Node`, `SoilEdge_FieldNode_v3`, and `SoilEdge_ESP32`, `GPIO 4` is used by **DHT11**, so MAX485 `RE` is on **`GPIO 18`**, MAX485 `DE` is on **`GPIO 19`**, HW-103 soil moisture is on **`GPIO 35`**, and MAX485 is powered at **`3.3V`** so `RO → GPIO 16` is 3.3V-logic safe.

| Component | Pin | Connects To |
|---|---|---|
| **ESP32** | `3V3` | MAX485 VCC (3.3V), HW-103 VCC, DHT11 VCC + 10k pull-ups |
| **ESP32** | `VIN` | `+5V BUS` (from LM2596 12V→5.00V buck + 100µF/0.1µF decoupling) |
| **ESP32** | `GND` | Common `GND BUS` (ESP32 + MAX485 + 7-in-1 + LM2596 + Relays) |
| **ESP32** | `GPIO 16 (RX2)` | MAX485 `RO` |
| **ESP32** | `GPIO 17 (TX2)` | MAX485 `DI` |
| **ESP32** | `GPIO 18` | MAX485 `RE` |
| **ESP32** | `GPIO 19` | MAX485 `DE` |
| **ESP32** | `GPIO 35 (ADC1_CH7)` | HW-103 Soil Moisture `AO` (direct 3.3V, no switch) |
| **ESP32** | `GPIO 4` | DHT11 `DATA` (10k pull-up to 3.3V) |
| **ESP32** | `GPIO 34` | Turbidity `AO` (5V via 5.6k / 10k divider) |
| **ESP32** | `GPIO 27` | Water Flow Sensor `SIG` (10k pull-up to 3.3V) |
| **ESP32** | `GPIO 23` / `GPIO 22` | 2-Channel Active-LOW Relay `IN1` (K1 Pump) / `IN2` (K2 Fert Valve) |
| **MAX485** | `A` / `B` | Sensor Yellow (`A`) / Blue or Green (`B`) |
| **+5V BUS** | `5.00V` | NPK 7-in-1 VCC (Red), Turbidity VCC, Flow VCC, Relay VCC |

---

## 📡 Modbus RTU Register Map

The sensor uses **Modbus Function Code 0x03** (Read Holding Registers) with Slave ID **0x01**.

| Parameter | Register Address | Modbus Frame (Hex) | Scale Factor | Unit |
|-----------|------------------|-------------------|--------------|------|
| **Moisture** | 0x0000 | `01 03 00 00 00 01 84 0A` | ÷ 10 | % |
| **Temperature** | 0x0001 | `01 03 00 01 00 01 D5 CA` | ÷ 10 | °C |
| **EC (Conductivity)** | 0x0002 | `01 03 00 02 00 01 25 CA` | × 1 | µS/cm |
| **pH** | 0x0003 | `01 03 00 03 00 01 74 0A` | ÷ 10 | pH |
| **Nitrogen (N)** | 0x0004 | `01 03 00 04 00 01 C5 CB` | × 1 | mg/kg |
| **Phosphorus (P)** | 0x0005 | `01 03 00 05 00 01 94 0B` | × 1 | mg/kg |
| **Potassium (K)** | 0x0006 | `01 03 00 06 00 01 64 0B` | × 1 | mg/kg |

### Modbus Frame Format

**Request Frame:**
```
[Slave ID] [Function] [Start Addr Hi] [Start Addr Lo] [Count Hi] [Count Lo] [CRC Lo] [CRC Hi]
   0x01       0x03         0x00            0x00          0x00        0x01      CRC     CRC
```

**Response Frame:**
```
[Slave ID] [Function] [Byte Count] [Data Hi] [Data Lo] [CRC Lo] [CRC Hi]
   0x01       0x03         0x02      Value    Value     CRC      CRC
```

---

## 💻 ESP32 Code Changes

### 1. Update Pin Definitions

```cpp
// OLD: Separate sensor pins
// #define SOIL_MOISTURE_PIN  34
// #define DHT_PIN           15
// #define PH_SENSOR_PIN     35
// #define EC_SENSOR_PIN     36

// NEW: RS485 Communication pins
#define RS485_RX          16    // ESP32 RX2 (Hardware Serial2)
#define RS485_TX          17    // ESP32 TX2 (Hardware Serial2)
#define RS485_DE_RE       4     // Driver/Receiver Enable (tied together)

// Existing relay pins (unchanged)
#define PUMP_RELAY_PIN    26
#define FERT_RELAY_PIN    27
```

### 2. Update Libraries and Global Variables

```cpp
#include <Arduino.h>
#include <WiFi.h>
#include <HTTPClient.h>
#include <ArduinoJson.h>

// NEW: Hardware Serial for RS485
HardwareSerial RS485Serial(2); // Use UART2

// Modbus configuration
#define MODBUS_BAUD       4800    // Sensor default baud rate
#define MODBUS_SLAVE_ID   0x01    // Sensor slave address
#define MODBUS_TIMEOUT    1000    // Response timeout (ms)

// Modbus request frames
const uint8_t MODBUS_READ_MOISTURE[]    = {0x01, 0x03, 0x00, 0x00, 0x00, 0x01, 0x84, 0x0A};
const uint8_t MODBUS_READ_TEMP[]        = {0x01, 0x03, 0x00, 0x01, 0x00, 0x01, 0xD5, 0xCA};
const uint8_t MODBUS_READ_EC[]          = {0x01, 0x03, 0x00, 0x02, 0x00, 0x01, 0x25, 0xCA};
const uint8_t MODBUS_READ_PH[]          = {0x01, 0x03, 0x00, 0x03, 0x00, 0x01, 0x74, 0x0A};
const uint8_t MODBUS_READ_NITROGEN[]    = {0x01, 0x03, 0x00, 0x04, 0x00, 0x01, 0xC5, 0xCB};
const uint8_t MODBUS_READ_PHOSPHORUS[]  = {0x01, 0x03, 0x00, 0x05, 0x00, 0x01, 0x94, 0x0B};
const uint8_t MODBUS_READ_POTASSIUM[]   = {0x01, 0x03, 0x00, 0x06, 0x00, 0x01, 0x64, 0x0B};

// Updated sensor reading structure
struct SensorReading {
  float moisture;      // %
  float temperature;   // °C
  float ec;            // µS/cm (convert to dS/m: ÷ 1000)
  float ph;            // pH
  uint16_t nitrogen;   // mg/kg (NEW)
  uint16_t phosphorus; // mg/kg (NEW)
  uint16_t potassium;  // mg/kg (NEW)
  unsigned long timestamp;
};
```

### 3. Add Modbus Communication Functions

```cpp
// Set RS485 to transmit mode
void rs485Transmit() {
  digitalWrite(RS485_DE_RE, HIGH);
  delayMicroseconds(50); // Small delay for mode switching
}

// Set RS485 to receive mode
void rs485Receive() {
  digitalWrite(RS485_DE_RE, LOW);
  delayMicroseconds(50);
}

// Calculate Modbus CRC16 (for validation)
uint16_t calculateCRC(const uint8_t *data, uint8_t len) {
  uint16_t crc = 0xFFFF;
  for (uint8_t i = 0; i < len; i++) {
    crc ^= data[i];
    for (uint8_t j = 0; j < 8; j++) {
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

// Send Modbus request and read response
bool modbusReadRegister(const uint8_t *request, uint8_t requestLen, uint16_t &value) {
  // Clear any previous data
  while (RS485Serial.available()) {
    RS485Serial.read();
  }
  
  // Send request
  rs485Transmit();
  RS485Serial.write(request, requestLen);
  RS485Serial.flush();
  rs485Receive();
  
  // Wait for response (7 bytes expected)
  unsigned long startTime = millis();
  while (RS485Serial.available() < 7) {
    if (millis() - startTime > MODBUS_TIMEOUT) {
      Serial.println("Modbus timeout!");
      return false;
    }
    delay(10);
  }
  
  // Read response
  uint8_t response[7];
  for (int i = 0; i < 7; i++) {
    response[i] = RS485Serial.read();
  }
  
  // Validate response
  if (response[0] != MODBUS_SLAVE_ID || response[1] != 0x03) {
    Serial.println("Invalid Modbus response!");
    return false;
  }
  
  // Verify CRC
  uint16_t receivedCRC = (response[6] << 8) | response[5];
  uint16_t calculatedCRC = calculateCRC(response, 5);
  if (receivedCRC != calculatedCRC) {
    Serial.println("CRC mismatch!");
    return false;
  }
  
  // Extract value (bytes 3 and 4)
  value = (response[3] << 8) | response[4];
  return true;
}
```

### 4. Update Sensor Reading Function

```cpp
// NEW: Read all 7 parameters from NPK sensor
SensorReading readSensors() {
  SensorReading reading;
  reading.timestamp = millis();
  
  uint16_t rawValue;
  
  // Read Moisture (0x0000) - Scale: ÷10
  if (modbusReadRegister(MODBUS_READ_MOISTURE, 8, rawValue)) {
    reading.moisture = rawValue / 10.0;
    Serial.printf("Moisture: %.1f%%\n", reading.moisture);
  } else {
    reading.moisture = -1.0;
    Serial.println("Failed to read moisture");
  }
  delay(100);
  
  // Read Temperature (0x0001) - Scale: ÷10
  if (modbusReadRegister(MODBUS_READ_TEMP, 8, rawValue)) {
    reading.temperature = rawValue / 10.0;
    Serial.printf("Temperature: %.1f°C\n", reading.temperature);
  } else {
    reading.temperature = -1.0;
    Serial.println("Failed to read temperature");
  }
  delay(100);
  
  // Read EC (0x0002) - Units: µS/cm
  if (modbusReadRegister(MODBUS_READ_EC, 8, rawValue)) {
    reading.ec = rawValue / 1000.0; // Convert to dS/m for ML model
    Serial.printf("EC: %.2f dS/m (%.0f µS/cm)\n", reading.ec, (float)rawValue);
  } else {
    reading.ec = -1.0;
    Serial.println("Failed to read EC");
  }
  delay(100);
  
  // Read pH (0x0003) - Scale: ÷10
  if (modbusReadRegister(MODBUS_READ_PH, 8, rawValue)) {
    reading.ph = rawValue / 10.0;
    Serial.printf("pH: %.1f\n", reading.ph);
  } else {
    reading.ph = -1.0;
    Serial.println("Failed to read pH");
  }
  delay(100);
  
  // Read Nitrogen (0x0004) - Units: mg/kg
  if (modbusReadRegister(MODBUS_READ_NITROGEN, 8, rawValue)) {
    reading.nitrogen = rawValue;
    Serial.printf("Nitrogen: %d mg/kg\n", reading.nitrogen);
  } else {
    reading.nitrogen = 0;
    Serial.println("Failed to read nitrogen");
  }
  delay(100);
  
  // Read Phosphorus (0x0005) - Units: mg/kg
  if (modbusReadRegister(MODBUS_READ_PHOSPHORUS, 8, rawValue)) {
    reading.phosphorus = rawValue;
    Serial.printf("Phosphorus: %d mg/kg\n", reading.phosphorus);
  } else {
    reading.phosphorus = 0;
    Serial.println("Failed to read phosphorus");
  }
  delay(100);
  
  // Read Potassium (0x0006) - Units: mg/kg
  if (modbusReadRegister(MODBUS_READ_POTASSIUM, 8, rawValue)) {
    reading.potassium = rawValue;
    Serial.printf("Potassium: %d mg/kg\n", reading.potassium);
  } else {
    reading.potassium = 0;
    Serial.println("Failed to read potassium");
  }
  
  Serial.println("─────────────────────────────");
  
  return reading;
}
```

### 5. Update setup() Function

```cpp
void setup() {
  Serial.begin(115200);
  Serial.println("\n🌾 Krishi Smart Agriculture - NPK 7-in-1 Sensor");
  
  // Initialize RS485 communication
  RS485Serial.begin(MODBUS_BAUD, SERIAL_8N1, RS485_RX, RS485_TX);
  pinMode(RS485_DE_RE, OUTPUT);
  rs485Receive(); // Start in receive mode
  
  // Initialize relay pins (unchanged)
  pinMode(PUMP_RELAY_PIN, OUTPUT);
  pinMode(FERT_RELAY_PIN, OUTPUT);
  digitalWrite(PUMP_RELAY_PIN, LOW);
  digitalWrite(FERT_RELAY_PIN, LOW);
  
  // WiFi setup (unchanged)
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  while (WiFi.status() != WL_CONNECTED) {
    delay(500);
    Serial.print(".");
  }
  Serial.println("\nWiFi Connected!");
  
  Serial.println("✅ System ready!");
}
```

### 6. Update Telemetry JSON

```cpp
void post_telemetry(SensorReading& r, int actionCode) {
  if (WiFi.status() != WL_CONNECTED) {
    Serial.println("WiFi not connected, skipping telemetry");
    return;
  }
  
  HTTPClient http;
  http.begin(API_ENDPOINT "/api/telemetry");
  http.addHeader("Content-Type", "application/json");
  
  // Build JSON with NPK data
  StaticJsonDocument<512> doc;
  doc["device_id"] = DEVICE_ID;
  doc["field_id"] = FIELD_ID;
  doc["moisture"] = r.moisture;
  doc["temperature"] = r.temperature;
  doc["ec"] = r.ec;
  doc["ph"] = r.ph;
  doc["nitrogen"] = r.nitrogen;        // NEW
  doc["phosphorus"] = r.phosphorus;    // NEW
  doc["potassium"] = r.potassium;      // NEW
  doc["action_code"] = actionCode;
  doc["timestamp"] = r.timestamp;
  
  String jsonStr;
  serializeJson(doc, jsonStr);
  
  int httpCode = http.POST(jsonStr);
  if (httpCode == 200) {
    Serial.println("✅ Telemetry sent successfully");
  } else {
    Serial.printf("❌ Telemetry failed: %d\n", httpCode);
  }
  
  http.end();
}
```

---

## 🗄️ Backend Database Changes

### Update PostgreSQL Schema

```sql
-- Add NPK columns to sensor_readings table
ALTER TABLE sensor_readings
ADD COLUMN nitrogen INTEGER,
ADD COLUMN phosphorus INTEGER,
ADD COLUMN potassium INTEGER;

-- Add indexes for NPK queries
CREATE INDEX idx_sensor_readings_nitrogen ON sensor_readings(nitrogen);
CREATE INDEX idx_sensor_readings_phosphorus ON sensor_readings(phosphorus);
CREATE INDEX idx_sensor_readings_potassium ON sensor_readings(potassium);

-- Update comments
COMMENT ON COLUMN sensor_readings.nitrogen IS 'Nitrogen content in mg/kg';
COMMENT ON COLUMN sensor_readings.phosphorus IS 'Phosphorus content in mg/kg';
COMMENT ON COLUMN sensor_readings.potassium IS 'Potassium content in mg/kg';
```

### Update SQLAlchemy Model

File: `backend/app/models.py`

```python
class SensorReading(Base):
    __tablename__ = "sensor_readings"
    
    id = Column(Integer, primary_key=True, index=True)
    field_id = Column(Integer, ForeignKey("fields.id"), nullable=False)
    device_id = Column(String, nullable=True)
    
    # Existing columns
    moisture = Column(Float, nullable=False)
    temperature = Column(Float, nullable=False)
    ec = Column(Float, nullable=False)
    ph = Column(Float, nullable=False)
    
    # NEW: NPK columns
    nitrogen = Column(Integer, nullable=True)      # mg/kg
    phosphorus = Column(Integer, nullable=True)    # mg/kg
    potassium = Column(Integer, nullable=True)     # mg/kg
    
    action_code = Column(Integer, nullable=True)
    timestamp = Column(DateTime, default=datetime.utcnow)
    created_at = Column(DateTime, default=datetime.utcnow)
```

### Update Pydantic Schema

File: `backend/app/schemas.py`

```python
class SensorReadingCreate(BaseModel):
    field_id: int
    device_id: Optional[str] = None
    moisture: float
    temperature: float
    ec: float
    ph: float
    nitrogen: Optional[int] = None      # NEW
    phosphorus: Optional[int] = None    # NEW
    potassium: Optional[int] = None     # NEW
    action_code: Optional[int] = None
    timestamp: Optional[datetime] = None

class SensorReadingResponse(BaseModel):
    id: int
    field_id: int
    device_id: Optional[str]
    moisture: float
    temperature: float
    ec: float
    ph: float
    nitrogen: Optional[int]             # NEW
    phosphorus: Optional[int]           # NEW
    potassium: Optional[int]            # NEW
    action_code: Optional[int]
    timestamp: datetime
    created_at: datetime
    
    class Config:
        from_attributes = True
```

---

## 🎨 Frontend Dashboard Updates

### Update Chart to Show NPK

File: `frontend/dashboard.html`

```javascript
// Add NPK chart after existing charts
function createNPKChart(canvasId, data) {
    const ctx = document.getElementById(canvasId).getContext('2d');
    return new Chart(ctx, {
        type: 'bar',
        data: {
            labels: ['Nitrogen (N)', 'Phosphorus (P)', 'Potassium (K)'],
            datasets: [{
                label: 'NPK Levels (mg/kg)',
                data: [
                    data.nitrogen || 0,
                    data.phosphorus || 0,
                    data.potassium || 0
                ],
                backgroundColor: [
                    'rgba(75, 192, 192, 0.6)',   // Cyan for N
                    'rgba(255, 159, 64, 0.6)',   // Orange for P
                    'rgba(153, 102, 255, 0.6)'   // Purple for K
                ],
                borderColor: [
                    'rgba(75, 192, 192, 1)',
                    'rgba(255, 159, 64, 1)',
                    'rgba(153, 102, 255, 1)'
                ],
                borderWidth: 2
            }]
        },
        options: {
            responsive: true,
            scales: {
                y: {
                    beginAtZero: true,
                    title: {
                        display: true,
                        text: 'mg/kg'
                    }
                }
            },
            plugins: {
                legend: {
                    display: false
                },
                title: {
                    display: true,
                    text: 'Soil NPK Nutrients'
                }
            }
        }
    });
}

// Update live data display
function updateLiveData(data) {
    document.getElementById('moisture-value').textContent = 
        data.moisture ? data.moisture.toFixed(1) + '%' : 'N/A';
    document.getElementById('temp-value').textContent = 
        data.temperature ? data.temperature.toFixed(1) + '°C' : 'N/A';
    document.getElementById('ec-value').textContent = 
        data.ec ? data.ec.toFixed(2) + ' dS/m' : 'N/A';
    document.getElementById('ph-value').textContent = 
        data.ph ? data.ph.toFixed(1) : 'N/A';
    
    // NEW: Display NPK values
    document.getElementById('nitrogen-value').textContent = 
        data.nitrogen ? data.nitrogen + ' mg/kg' : 'N/A';
    document.getElementById('phosphorus-value').textContent = 
        data.phosphorus ? data.phosphorus + ' mg/kg' : 'N/A';
    document.getElementById('potassium-value').textContent = 
        data.potassium ? data.potassium + ' mg/kg' : 'N/A';
}
```

### Add NPK Display Cards

```html
<!-- Add after existing sensor cards -->
<div class="card">
    <h3>Nitrogen (N)</h3>
    <div class="value" id="nitrogen-value">-- mg/kg</div>
    <div class="label">Leaf Growth</div>
</div>

<div class="card">
    <h3>Phosphorus (P)</h3>
    <div class="value" id="phosphorus-value">-- mg/kg</div>
    <div class="label">Root & Flower</div>
</div>

<div class="card">
    <h3>Potassium (K)</h3>
    <div class="value" id="potassium-value">-- mg/kg</div>
    <div class="label">Overall Health</div>
</div>

<!-- NPK Chart Canvas -->
<canvas id="npkChart"></canvas>
```

---

## 🧪 Testing & Calibration

### 1. Hardware Test

```cpp
// Simple test sketch to verify Modbus communication
void loop() {
    Serial.println("\n=== NPK 7-in-1 Sensor Test ===");
    
    SensorReading reading = readSensors();
    
    Serial.printf("\n📊 Results:\n");
    Serial.printf("  Moisture:    %.1f%%\n", reading.moisture);
    Serial.printf("  Temperature: %.1f°C\n", reading.temperature);
    Serial.printf("  EC:          %.2f dS/m\n", reading.ec);
    Serial.printf("  pH:          %.1f\n", reading.ph);
    Serial.printf("  Nitrogen:    %d mg/kg\n", reading.nitrogen);
    Serial.printf("  Phosphorus:  %d mg/kg\n", reading.phosphorus);
    Serial.printf("  Potassium:   %d mg/kg\n", reading.potassium);
    
    delay(10000); // Read every 10 seconds
}
```

### 2. Troubleshooting

| Issue | Solution |
|-------|----------|
| **All readings are 0 or 65535** | Swap A and B wires on RS485 connection |
| **No response / timeout** | Check baud rate (try 4800 or 9600), verify wiring, check power supply |
| **Erratic readings** | Add 120Ω termination resistor between A and B at sensor end |
| **CRC errors** | Ensure common ground, check cable length (<100m for RS485), use shielded cable |
| **Sensor not detected** | Verify sensor slave ID (default 0x01), check if sensor is powered |

### 3. Calibration

The sensor comes pre-calibrated from the factory. However, for best accuracy:

1. **pH Calibration:** Use pH 4.0, 7.0, and 10.0 buffer solutions
2. **EC Calibration:** Use standard EC solution (1413 µS/cm)
3. **NPK Verification:** Compare readings with lab soil test

---

## ✅ Benefits of NPK 7-in-1 Sensor

| Feature | Old Setup | New NPK 7-in-1 |
|---------|-----------|----------------|
| **Sensors needed** | 4 separate sensors | 1 integrated sensor |
| **Wiring complexity** | Multiple analog pins + I2C | Single RS485 cable |
| **Power consumption** | ~0.5W | 0.15W |
| **Reliability** | Prone to corrosion | IP68 waterproof, 316 SS |
| **Accuracy** | Varies by sensor | ±2% FS uniform |
| **Installation** | Multiple probes | Single probe |
| **Data quality** | Different brands/specs | Consistent & calibrated |
| **NPK measurement** | ❌ Not available | ✅ Direct N-P-K |
| **Response time** | Varies (1-5s) | <1 second |
| **Lifespan** | 1-2 years | 5+ years |
| **Cost** | Higher total | Lower total |

---

## 📚 Additional Resources

- [GitHub NPK 7-in-1 Arduino Library](https://github.com/momar82/NPK-7-in-1)
- [Last Minute Engineers Tutorial](https://lastminuteengineers.com/soil-npk-sensor-arduino-tutorial/)
- [Modbus RTU Protocol Specification](http://www.modbus.org/docs/Modbus_over_serial_line_V1_02.pdf)
- [RS485 Communication Guide](https://www.ti.com/lit/an/slyt324/slyt324.pdf)

---

## 🎯 Summary

**Changes Required:**

✅ Hardware wiring changes (ESP32 → MAX485 → Sensor)  
✅ ESP32 code updates (RS485 Modbus communication)  
✅ Database schema migration (add NPK columns)  
✅ Backend API updates (models & schemas)  
✅ Frontend dashboard updates (NPK display & charts)  

**Advantages:**

✅ Single professional-grade sensor replaces 4+ sensors  
✅ Direct NPK measurement (N, P, K nutrients)  
✅ Industrial RS485 Modbus RTU protocol  
✅ IP68 waterproof with 5+ year lifespan  
✅ Lower power consumption (0.15W vs 0.5W+)  
✅ Faster response time (<1 second)  
✅ Better accuracy (±2% FS)  
✅ Easier installation and maintenance  

This upgrade significantly improves your Krishi platform's sensing capabilities! 🚀

---

**Next Steps:**

1. Wire the sensor according to the diagram
2. Update ESP32 code with Modbus communication
3. Run database migration to add NPK columns
4. Update backend API to handle NPK data
5. Update frontend to display NPK values
6. Test and calibrate the sensor
7. Deploy to production

Good luck with your integration! 🌾
