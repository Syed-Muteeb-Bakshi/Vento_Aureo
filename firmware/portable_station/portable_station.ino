/* portable_station.ino - Vento Aureo portable kit (PORTABLE-01).
   USB powered, home Wi-Fi, no GPS, no OLED.
   Switch sensors on ONE AT A TIME while bringing up the hardware. */
#define ENABLE_BMP280  1   // GY-BMP280-3.3 on I2C: SDA GPIO21, SCL GPIO22, SDO -> GND (address 0x76)
#define ENABLE_DHT11   1   // DHT11 data -> GPIO4, 3V3 power (humidity; temperature only as a fallback)
#define ENABLE_MQ135   1   // analog out -> GPIO34 through the 10k/15k divider, VCC from VIN

#include "vento_common.h"

const unsigned long SAMPLE_INTERVAL_MS = 30000;   // page's OFFLINE_AFTER_MS must stay at 3x this
unsigned long lastSampleMs = 0;

#if ENABLE_BMP280
#include <Wire.h>
#include <Adafruit_Sensor.h>
#include <Adafruit_BMP280.h>
Adafruit_BMP280 bmp;
bool haveBMP = false;
#endif

#if ENABLE_DHT11
#include <DHT.h>
DHT dht(4, DHT11);
#endif

void setup() {
  initCommon();
#if ENABLE_BMP280
  Wire.begin(21, 22);
  haveBMP = bmp.begin(0x76) || bmp.begin(0x77);
  if (!haveBMP) Serial.println("BMP280 not found (check SDA/SCL/power; try tying CSB to 3V3)");
#endif
#if ENABLE_DHT11
  dht.begin();
#endif
  lastSampleMs = millis() - SAMPLE_INTERVAL_MS + 5000;   // first sample after about 5 s
}

void loop() {
  keepOnline();
  if (millis() - lastSampleMs < SAMPLE_INTERVAL_MS) return;
  lastSampleMs = millis();

  String payload = "{\"device_id\":\"PORTABLE-01\",\"device_type\":\"portable\"";
  String iso = getIsoUtc();
  if (iso.length()) payload += ",\"timestamp\":\"" + iso + "\"";

  bool haveTemp = false;   // becomes true once a temperature is in the payload

#if ENABLE_BMP280
  if (haveBMP) {
    float t = bmp.readTemperature();
    float p = bmp.readPressure() / 100.0f;
    if (!isnan(t) && !isnan(p) && t > -40 && t < 85 && p > 300 && p < 1100) {
      Serial.printf("BMP280    T=%.1f C  P=%.1f hPa\n", t, p);
      addNum(payload, "temperature", t, 1);
      addNum(payload, "pressure", p, 1);
      haveTemp = true;
    } else {
      Serial.println("BMP280: reading out of range, skipped");
    }
  }
#endif

#if ENABLE_DHT11
  float h  = dht.readHumidity();
  float dt = dht.readTemperature();
  if (!isnan(h) && h >= 0 && h <= 100) {
    Serial.printf("DHT11     RH=%.0f %%\n", h);
    addNum(payload, "humidity", h, 0);
  } else {
    Serial.println("DHT11: no valid humidity (check wiring)");
  }
  if (!haveTemp && !isnan(dt)) {   // only if the BMP280 gave no temperature
    Serial.printf("DHT11     T=%.0f C (fallback)\n", dt);
    addNum(payload, "temperature", dt, 0);
  }
#endif

#if ENABLE_MQ135
  long sum = 0;
  for (int i = 0; i < 16; i++) { sum += analogRead(34); delay(5); }
  int mq = sum / 16;
  if (mq > 0 && mq < 4095) {
    Serial.printf("MQ135     raw=%d (0-4095, uncalibrated)\n", mq);
    addNum(payload, "mq135_raw", mq);
  } else {
    Serial.println("MQ135: raw 0 or 4095 means unplugged or overloaded, skipped");
  }
#endif

  payload += "}";
  deliver(payload);
}