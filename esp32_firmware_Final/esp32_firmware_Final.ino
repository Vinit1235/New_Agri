#include <ESP8266WiFi.h>
#include <ESP8266WebServer.h>
#include <DHT.h>
#include <math.h>

// =====================================================
// 1. WIFI CONFIGURATION
// =====================================================

const char* WIFI_SSID = "Tenda_D5B760";
const char* WIFI_PASSWORD = "admin123";

// =====================================================
// 2. SENSOR PINS & CALIBRATION
// =====================================================

#define LDR_PIN D5
#define SOIL_PIN A0
#define DHT_PIN D4
#define DHT_TYPE DHT11

const int LDR_BRIGHT_LEVEL = LOW;
const int SOIL_DRY_RAW = 850;
const int SOIL_WET_RAW = 350;

// =====================================================
// 3. OBJECTS & VARIABLES
// =====================================================

DHT dht(DHT_PIN, DHT_TYPE);
ESP8266WebServer server(80);

float temperatureC = NAN;
float humidity = NAN;
float heatIndexC = NAN;

int soilRaw = 0;
int soilPercent = 0;

bool isBright = false;
bool dhtOk = false;

unsigned long lastSensorRead = 0;
const unsigned long SENSOR_INTERVAL = 2500;

// =====================================================
// 4. LIGHTWEIGHT DASHBOARD HTML
// =====================================================

const char dashboard[] PROGMEM = R"rawliteral(
<!DOCTYPE html>
<html>
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Smart Agriculture Dashboard</title>
<style>
  body { font-family: sans-serif; background: #f1f5f9; padding: 20px; color: #1e293b; }
  h1 { color: #14532d; text-align: center; margin-bottom: 20px; }
  .grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 15px; }
  .card { background: white; padding: 20px; border-radius: 10px; box-shadow: 0 2px 8px rgba(0,0,0,0.1); }
  .title { font-size: 14px; color: #64748b; }
  .val { font-size: 28px; font-weight: bold; margin: 10px 0; color: #16a34a; }
  .top-status { text-align: center; margin-bottom: 15px; font-weight: bold; }
</style>
</head>
<body>

  <h1>Smart Agriculture Dashboard</h1>
  <div class="top-status">
    Status: <span id="status" style="color:orange;">Connecting...</span> | 
    Last Update: <span id="update">--</span>
  </div>

  <div class="grid">
    <div class="card"><div class="title">Temperature</div><div class="val" id="temp">--</div></div>
    <div class="card"><div class="title">Humidity</div><div class="val" id="hum">--</div></div>
    <div class="card"><div class="title">Soil Moisture</div><div class="val" id="soil">--</div></div>
    <div class="card"><div class="title">Light</div><div class="val" id="light">--</div></div>
    <div class="card"><div class="title">Soil Raw (ADC)</div><div class="val" id="soilRaw">--</div></div>
  </div>

<script>
async function fetchData() {
  try {
    const res = await fetch('/api/data');
    if (!res.ok) throw new Error("HTTP error " + res.status);
    const data = await res.json();
    
    document.getElementById('temp').textContent = (data.temperature !== null ? data.temperature.toFixed(1) : '--') + ' °C';
    document.getElementById('hum').textContent = (data.humidity !== null ? data.humidity.toFixed(1) : '--') + ' %';
    document.getElementById('soil').textContent = data.soilPercent + ' %';
    document.getElementById('light').textContent = data.light;
    document.getElementById('soilRaw').textContent = data.soilRaw;
    
    document.getElementById('status').textContent = 'Online';
    document.getElementById('status').style.color = 'green';
    document.getElementById('update').textContent = new Date().toLocaleTimeString();
  } catch (err) {
    document.getElementById('status').textContent = 'Fetch Error: ' + err.message;
    document.getElementById('status').style.color = 'red';
  }
}

fetchData();
setInterval(fetchData, 3000);
</script>
</body>
</html>
)rawliteral";

// =====================================================
// 5. HELPER FUNCTIONS & SENSOR READING
// =====================================================

int calculateSoilPercentage(int rawValue) {
    if (SOIL_DRY_RAW == SOIL_WET_RAW) return 0;
    float percentage = ((float)(SOIL_DRY_RAW - rawValue) / (float)(SOIL_DRY_RAW - SOIL_WET_RAW)) * 100.0;
    return constrain((int)round(percentage), 0, 100);
}

void readSensors(bool forceRead = false) {
    unsigned long currentTime = millis();
    if (!forceRead && (currentTime - lastSensorRead < SENSOR_INTERVAL)) return;

    lastSensorRead = currentTime;
    soilRaw = analogRead(SOIL_PIN);
    soilPercent = calculateSoilPercentage(soilRaw);
    isBright = (digitalRead(LDR_PIN) == LDR_BRIGHT_LEVEL);

    float newHumidity = dht.readHumidity();
    float newTemperature = dht.readTemperature();

    if (isfinite(newHumidity) && isfinite(newTemperature)) {
        humidity = newHumidity;
        temperatureC = newTemperature;
        dhtOk = true;
    } else {
        dhtOk = false;
    }
}

// =====================================================
// 6. JSON API RESPONSE
// =====================================================

String buildJsonResponse() {
    String json = "{";
    json += "\"temperature\":" + (isfinite(temperatureC) ? String(temperatureC, 1) : "null") + ",";
    json += "\"humidity\":" + (isfinite(humidity) ? String(humidity, 1) : "null") + ",";
    json += "\"soilRaw\":" + String(soilRaw) + ",";
    json += "\"soilPercent\":" + String(soilPercent) + ",";
    json += "\"light\":\"" + String(isBright ? "Bright" : "Dark") + "\"";
    json += "}";
    return json;
}

// =====================================================
// 7. WEB ROUTES & SETUP
// =====================================================

void handleRoot() {
    server.sendHeader("Access-Control-Allow-Origin", "*");
    server.send_P(200, "text/html", dashboard);
}

void handleData() {
    readSensors();
    server.sendHeader("Cache-Control", "no-cache");
    server.sendHeader("Access-Control-Allow-Origin", "*");
    server.send(200, "application/json", buildJsonResponse());
}

void setup() {
    Serial.begin(115200);
    pinMode(LDR_PIN, INPUT);
    pinMode(SOIL_PIN, INPUT);
    dht.begin();

    WiFi.mode(WIFI_STA);
    WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
    
    while (WiFi.status() != WL_CONNECTED) {
        delay(500);
        Serial.print(".");
    }
    
    Serial.println("\nConnected! IP: " + WiFi.localIP().toString());

    server.on("/", HTTP_GET, handleRoot);
    server.on("/api/data", HTTP_GET, handleData);
    server.begin();
}

void loop() {
    server.handleClient();
    readSensors();
    yield();
}