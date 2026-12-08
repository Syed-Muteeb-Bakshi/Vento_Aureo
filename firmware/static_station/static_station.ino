/* static_station.ino - Vento Aureo static station (STATION-01). No GPS on this kit.
   Switch sensors on ONE AT A TIME while bringing up the hardware. */
#define ENABLE_PMS     1   // PMS7003, UART2: sensor TX -> GPIO16, sensor RX -> GPIO17
#define ENABLE_BME680  1   // I2C SDA 21, SCL 22: temperature, humidity, pressure
#define ENABLE_MHZ19   1   // MH-Z19E, UART1: sensor TX -> GPIO4, sensor RX -> GPIO5
#define ENABLE_MQ135   1   // analog out -> GPIO34, through the 10k/15k divider
#define ENABLE_CH2O    1   // DFRobot SEN0563 HCHO, analog out -> GPIO35 (ADC1, powered from 3.3V)
#define ENABLE_OLED    0   // SSD1306 on the same I2C bus, address 0x3C

#include "vento_common.h"

const unsigned long SAMPLE_INTERVAL_MS = 30000;   // page's OFFLINE_AFTER_MS must stay at 3x this
unsigned long lastSampleMs = 0;

#if ENABLE_PMS
HardwareSerial PMS(2);
// PMS7003 frame, 32 bytes counted from the 0x42 header (check your datasheet):
//   bytes 4-9   PM1.0 / PM2.5 / PM10  "CF=1"
//   bytes 10-15 PM1.0 / PM2.5 / PM10  "atmospheric"   <- we use these
bool readPMS(uint16_t &pm1, uint16_t &pm25, uint16_t &pm10) {
  while (PMS.available()) PMS.read();                // drop old buffered frames
  unsigned long start = millis();
  uint8_t buf[32];
  while (millis() - start < 3000) {                  // the sensor sends a frame about every second
    if (!PMS.available()) { delay(5); continue; }
    if (PMS.read() != 0x42) continue;
    buf[0] = 0x42;
    if (PMS.readBytes(buf + 1, 31) != 31) return false;
    if (buf[1] != 0x4D) continue;
    uint16_t sum = 0;
    for (int i = 0; i < 30; i++) sum += buf[i];
    if (sum != (uint16_t)((buf[30] << 8) | buf[31])) return false;   // checksum failed
    pm1  = (buf[10] << 8) | buf[11];
    pm25 = (buf[12] << 8) | buf[13];
    pm10 = (buf[14] << 8) | buf[15];
    return true;
  }
  return false;
}
#endif

#if ENABLE_BME680
#include <Wire.h>
#include <Adafruit_Sensor.h>
#include <Adafruit_BME680.h>
Adafruit_BME680 bme;
bool haveBME = false;
#endif

#if ENABLE_MHZ19
HardwareSerial MHZ(1);
int readMHZ19() {                                     // returns ppm, or -1 if no valid reply
  static const uint8_t cmd[9] = {0xFF, 0x01, 0x86, 0, 0, 0, 0, 0, 0x79};
  while (MHZ.available()) MHZ.read();
  MHZ.write(cmd, 9);
  unsigned long start = millis();
  while (MHZ.available() < 9 && millis() - start < 500) delay(5);
  if (MHZ.available() < 9) return -1;
  uint8_t r[9];
  MHZ.readBytes(r, 9);
  uint8_t sum = 0;
  for (int i = 1; i < 8; i++) sum += r[i];
  if (r[0] != 0xFF || r[1] != 0x86 || (uint8_t)(0xFF - sum + 1) != r[8]) return -1;
  return r[2] * 256 + r[3];
}
#endif

#if ENABLE_OLED
#include <Wire.h>
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>
Adafruit_SSD1306 display(128, 64, &Wire);
bool haveOLED = false;
#endif

void setup() {
  initCommon();
#if ENABLE_BME680 || ENABLE_OLED
  Wire.begin(21, 22);
#endif
#if ENABLE_PMS
  PMS.begin(9600, SERIAL_8N1, 16, 17);
#endif
#if ENABLE_MHZ19
  MHZ.begin(9600, SERIAL_8N1, 26, 27);
#endif
#if ENABLE_BME680
  haveBME = bme.begin(0x77) || bme.begin(0x76);
  if (haveBME) {
    bme.setTemperatureOversampling(BME680_OS_8X);
    bme.setHumidityOversampling(BME680_OS_2X);
    bme.setPressureOversampling(BME680_OS_4X);
    bme.setIIRFilterSize(BME680_FILTER_SIZE_3);
    bme.setGasHeater(0, 0);   // heater off: it warms the chip and biases temperature and humidity
  } else {
    Serial.println("BME680 not found (check wiring / address)");
  }
#endif
#if ENABLE_OLED
  haveOLED = display.begin(SSD1306_SWITCHCAPVCC, 0x3C);
  if (!haveOLED) Serial.println("OLED not found");
#endif
  lastSampleMs = millis() - SAMPLE_INTERVAL_MS + 5000;   // first sample after about 5 s
}

void loop() {
  keepOnline();
  if (millis() - lastSampleMs < SAMPLE_INTERVAL_MS) return;
  lastSampleMs = millis();

  String payload = "{\"device_id\":\"STATION-01\",\"device_type\":\"static\"";
  String iso = getIsoUtc();
  if (iso.length()) payload += ",\"timestamp\":\"" + iso + "\"";

#if ENABLE_PMS
  uint16_t pm1, pm25, pm10;
  if (readPMS(pm1, pm25, pm10)) {
    Serial.printf("PMS7003   PM1.0=%u  PM2.5=%u  PM10=%u ug/m3\n", pm1, pm25, pm10);
    addNum(payload, "pm25", pm25);
    addNum(payload, "pm10", pm10);
  } else {
    Serial.println("PMS7003: no valid frame");
  }
#endif

#if ENABLE_BME680
  if (haveBME && bme.performReading()) {
    float t = bme.temperature;
    float h = constrain(bme.humidity, 0.0f, 100.0f);
    float p = bme.pressure / 100.0f;
    Serial.printf("BME680    T=%.1f C  RH=%.1f %%  P=%.1f hPa\n", t, h, p);
    addNum(payload, "temperature", t, 1);
    addNum(payload, "humidity", h, 1);
    addNum(payload, "pressure", p, 1);
  } else {
    Serial.println("BME680: no reading");
  }
#endif

#if ENABLE_MHZ19
  int co2 = readMHZ19();
  if (co2 > 0) {
    Serial.printf("MH-Z19E   CO2=%d ppm\n", co2);
    addNum(payload, "co2", co2);
  } else {
    Serial.println("MH-Z19E: no valid reading (still warming up?)");
  }
#endif

#if ENABLE_MQ135
  long sum = 0;
  for (int i = 0; i < 16; i++) { sum += analogRead(34); delay(5); }
  int mq = sum / 16;
  Serial.printf("MQ135     raw=%d (0-4095)\n", mq);
  addNum(payload, "mq135_raw", mq);
#endif

#if ENABLE_CH2O
  long ch2oSum = 0;
  for (int i = 0; i < 16; i++) { ch2oSum += analogRead(35); delay(5); }
  int ch2o = ch2oSum / 16;
  Serial.printf("CH2O      raw=%d (0-4095)\n", ch2o);
  addNum(payload, "ch2o_raw", ch2o);
#endif

#if ENABLE_OLED
  if (haveOLED) {
    display.clearDisplay();
    display.setTextSize(1);
    display.setTextColor(SSD1306_WHITE);
    display.setCursor(0, 0);
    display.printf("STATION-01 %s\n", WiFi.status() == WL_CONNECTED ? "online" : "offline");
    display.printf("IP %s\n", WiFi.localIP().toString().c_str());
    display.display();
  }
#endif

  payload += "}";
  deliver(payload);
}
