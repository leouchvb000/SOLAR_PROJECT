/*
 * ESP32 PV panel node: reads INA219 (V, I), BH1750 (light) and a panel-back temperature sensor,
 * averages the samples, POSTs them to the API, and shows the ML result on Serial, OLED, LEDs and buzzer.
 *
 * Libraries (Library Manager): Adafruit INA219, BH1750 (Christopher Laws), ArduinoJson (v7),
 *   Adafruit GFX, Adafruit SSD1306, and either OneWire + DallasTemperature (DS18B20) or DHT sensor library.
 * Pins follow your wiring diagram: I2C SDA 21 / SCL 22, temperature GPIO 4, LEDs 26/27/25, buzzer 33.
 */
#include <WiFi.h>
#include <WiFiClientSecure.h>
#include <HTTPClient.h>
#include <Wire.h>
#include <ArduinoJson.h>
#include <Adafruit_INA219.h>
#include <BH1750.h>
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>

// ---------- EDIT THESE ----------
const char* WIFI_SSID = "YOUR_WIFI_NAME";
const char* WIFI_PASS = "YOUR_WIFI_PASSWORD";
// Local test:  "http://192.168.137.1:8000/api/readings"  (laptop IP; check with ipconfig)
// Cloud:       "https://your-app.onrender.com/api/readings"
const char* API_URL = "http://192.168.137.1:8000/api/readings";
const char* API_KEY = "change-me";           // same as API_KEY on the server
const char* DEVICE_ID = "esp32-1";
const char* LABEL = "";                      // set to e.g. "Partial Shading" ONLY while logging your own training data
#define TEMP_SENSOR_DS18B20 1                // 1 = DS18B20 on the module back (as in the synopsis), 0 = DHT22
const unsigned long SEND_INTERVAL_MS = 10000;
const int SAMPLES = 10;                      // averaged per upload (noise filtering)
const float LUX_SCALE = 1.0;                 // calibrate: true lux / BH1750 lux
// --------------------------------

#define LED_G 26
#define LED_Y 27
#define LED_R 25
#define BUZZER 33
#define TEMP_PIN 4

#if TEMP_SENSOR_DS18B20
  #include <OneWire.h>
  #include <DallasTemperature.h>
  OneWire oneWire(TEMP_PIN);
  DallasTemperature tempSensor(&oneWire);
#else
  #include <DHT.h>
  DHT dht(TEMP_PIN, DHT22);
#endif

Adafruit_INA219 ina;
BH1750 lightMeter;
Adafruit_SSD1306 oled(128, 64, &Wire, -1);
bool inaOK = false, bhOK = false, oledOK = false;

float readTemp() {
#if TEMP_SENSOR_DS18B20
  tempSensor.requestTemperatures();
  float t = tempSensor.getTempCByIndex(0);
  return (t == DEVICE_DISCONNECTED_C) ? NAN : t;
#else
  return dht.readTemperature();
#endif
}

void show(const String& l1, const String& l2, const String& l3) {
  if (!oledOK) return;
  oled.clearDisplay(); oled.setTextColor(WHITE); oled.setTextSize(1);
  oled.setCursor(0, 0);  oled.println(l1);
  oled.setCursor(0, 22); oled.println(l2);
  oled.setCursor(0, 44); oled.println(l3);
  oled.display();
}

void setLeds(const String& sev, bool alert) {
  digitalWrite(LED_G, sev == "Normal" && !alert);
  digitalWrite(LED_Y, sev == "Low" || (alert && sev == "Normal") || sev == "Moderate");
  digitalWrite(LED_R, sev == "Critical");
  digitalWrite(BUZZER, sev == "Critical");
}

void connectWiFi() {
  if (WiFi.status() == WL_CONNECTED) return;
  WiFi.begin(WIFI_SSID, WIFI_PASS);
  for (int i = 0; i < 30 && WiFi.status() != WL_CONNECTED; i++) delay(500);
  Serial.println(WiFi.status() == WL_CONNECTED ? "WiFi OK " + WiFi.localIP().toString() : "WiFi failed");
}

void setup() {
  Serial.begin(115200);
  pinMode(LED_G, OUTPUT); pinMode(LED_Y, OUTPUT); pinMode(LED_R, OUTPUT); pinMode(BUZZER, OUTPUT);
  Wire.begin(21, 22);
  inaOK = ina.begin();
  // High-range light mode + low sensitivity so full sunlight (~100k lux) does not saturate the BH1750.
  bhOK = lightMeter.begin(BH1750::CONTINUOUS_HIGH_RES_MODE_2);
  if (bhOK) lightMeter.setMTreg(32);
  oledOK = oled.begin(SSD1306_SWITCHCAPVCC, 0x3C);
#if TEMP_SENSOR_DS18B20
  tempSensor.begin();
#else
  dht.begin();
#endif
  show("PV monitor", "Starting...", "");
  connectWiFi();
}

unsigned long lastSend = 0;

void loop() {
  if (millis() - lastSend < SEND_INTERVAL_MS) return;
  lastSend = millis();
  connectWiFi();

  // Average several samples to filter noise
  float v = 0, i_mA = 0, lux = 0, t = 0; int n = 0, nt = 0;
  for (int k = 0; k < SAMPLES; k++) {
    if (inaOK) { v += ina.getBusVoltage_V(); i_mA += ina.getCurrent_mA(); n++; }
    if (bhOK) lux += lightMeter.readLightLevel();
    float tt = readTemp(); if (!isnan(tt)) { t += tt; nt++; }
    delay(100);
  }
  if (!inaOK || !bhOK || n == 0 || nt == 0) {
    Serial.println("Sensor error: check INA219 / BH1750 / temperature wiring");
    show("SENSOR ERROR", "Check wiring", "");
    return;
  }
  v /= n; i_mA /= n; lux = lux / SAMPLES * LUX_SCALE; t /= nt;
  if (i_mA < 0) i_mA = 0;

  JsonDocument doc;
  doc["device_id"] = DEVICE_ID;
  doc["voltage"] = v;
  doc["current_ma"] = i_mA;
  doc["light_lux"] = lux;
  doc["temperature"] = t;
  if (strlen(LABEL) > 0) doc["label"] = LABEL;
  String body; serializeJson(doc, body);

  HTTPClient http;
  WiFiClientSecure secure;
  if (String(API_URL).startsWith("https")) { secure.setInsecure(); http.begin(secure, API_URL); }  // setInsecure: skips cert check, fine for a project demo
  else http.begin(API_URL);
  http.setTimeout(20000);                       // free cloud servers can take ~30 s to wake up
  http.addHeader("Content-Type", "application/json");
  http.addHeader("X-API-Key", API_KEY);
  int code = http.POST(body);

  if (code == 200) {
    JsonDocument res; deserializeJson(res, http.getString());
    String fault = res["fault"] | "?", sev = res["severity"] | "?";
    bool alert = res["alert"] | false;
    float loss = res["power_loss_pct"] | 0.0;
    Serial.printf("V=%.2f I=%.0fmA lux=%.0f T=%.1f -> %s | %s | loss %.0f%%%s\n", v, i_mA, lux, t, fault.c_str(), sev.c_str(), loss, alert ? " | ALERT" : "");
    show(fault, "Severity: " + sev, "Loss " + String(loss, 0) + "%  " + String(v, 1) + "V");
    setLeds(sev, alert);
  } else {
    Serial.printf("POST failed: %d\n", code);
    show("Upload failed", "HTTP " + String(code), "Retrying...");
  }
  http.end();
}
