/* smoke_test.ino - proves ESP32 -> Wi-Fi -> FastAPI works. No sensors, no data sent. */
#include <WiFi.h>
#include <HTTPClient.h>
#include "secrets.h"

void setup() {
  Serial.begin(115200);
  delay(500);
  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  Serial.print("Connecting");
  while (WiFi.status() != WL_CONNECTED) { delay(500); Serial.print("."); }
  Serial.printf("\nConnected. ESP32 IP: %s\n", WiFi.localIP().toString().c_str());
}

void loop() {
  HTTPClient http;
  String url = String("http://") + SERVER_HOST + ":" + SERVER_PORT + "/api/health";
  http.begin(url);
  int code = http.GET();
  Serial.printf("GET %s -> HTTP %d\n", url.c_str(), code);
  if (code > 0) Serial.println(http.getString());
  http.end();
  delay(5000);
}