/* vento_common.h - shared by both kits: Wi-Fi, UTC time, offline queue, HTTP POST. */
#pragma once
#include <WiFi.h>
#include <HTTPClient.h>
#include <SPIFFS.h>
#include <vector>
#include <time.h>
#include "secrets.h"   // WIFI_SSID, WIFI_PASSWORD, API_KEY, SERVER_HOST, SERVER_PORT

static const char* QUEUE_FILE = "/queue.txt";
static const int   MAX_QUEUE = 50;                    // beyond this the oldest sample is dropped
static unsigned long lastWifiTryMs = 0;
static const unsigned long WIFI_RETRY_MS = 10000;

// ---------- time (UTC) ----------
void initTime() { configTime(0, 0, "pool.ntp.org"); }   // 0, 0 = stay in UTC

String getIsoUtc() {
  time_t now = time(nullptr);
  if (now < 1700000000) return "";                      // clock not synced yet: server will stamp it
  struct tm t;
  gmtime_r(&now, &t);
  char buf[24];
  strftime(buf, sizeof(buf), "%Y-%m-%dT%H:%M:%SZ", &t);
  return String(buf);
}

// ---------- JSON helper: appends ,"key":value ----------
void addNum(String &json, const char* key, double value, int decimals = 0) {
  json += ",\"";
  json += key;
  json += "\":";
  json += String(value, decimals);
}

// ---------- offline queue (SPIFFS) ----------
bool initQueue() {
  if (!SPIFFS.begin(true)) return false;
  if (!SPIFFS.exists(QUEUE_FILE)) { File f = SPIFFS.open(QUEUE_FILE, FILE_WRITE); if (f) f.close(); }
  return true;
}

std::vector<String> readQueue() {
  std::vector<String> lines;
  File f = SPIFFS.open(QUEUE_FILE, FILE_READ);
  if (!f) return lines;
  while (f.available()) {
    String ln = f.readStringUntil('\n');
    ln.trim();
    if (ln.length()) lines.push_back(ln);
  }
  f.close();
  return lines;
}

void writeQueue(const std::vector<String> &lines) {
  File f = SPIFFS.open(QUEUE_FILE, FILE_WRITE);
  if (!f) return;
  for (const String &s : lines) f.println(s);
  f.close();
}

void enqueue(const String &payload) {
  std::vector<String> lines = readQueue();
  lines.push_back(payload);
  while ((int)lines.size() > MAX_QUEUE) lines.erase(lines.begin());
  writeQueue(lines);
}

// ---------- HTTP ----------
int postJson(const String &payload) {
  HTTPClient http;
  String url = String("http://") + SERVER_HOST + ":" + String(SERVER_PORT) + "/api/readings";
  http.begin(url);
  http.setTimeout(5000);
  http.addHeader("Content-Type", "application/json");
  http.addHeader("X-API-Key", API_KEY);
  int code = http.POST(payload);
  if (code > 0) Serial.printf("HTTP %d -> %s\n", code, http.getString().c_str());
  else          Serial.printf("HTTP failed: %s\n", http.errorToString(code).c_str());
  http.end();
  return code;
}

// Send queued samples oldest-first. 2xx = delivered. 4xx = the server rejected it for good
// (bad key or invalid data), so retrying is pointless: drop it. Anything else: try again later.
void flushQueue() {
  std::vector<String> lines = readQueue();
  if (lines.empty()) return;
  size_t i = 0;
  for (; i < lines.size(); i++) {
    int code = postJson(lines[i]);
    if (code >= 200 && code < 300) continue;
    if (code >= 400 && code < 500) { Serial.println("Dropping rejected queued sample"); continue; }
    break;                                              // network or server problem: keep the rest
  }
  lines.erase(lines.begin(), lines.begin() + i);
  writeQueue(lines);
}

// Live sample: send now; if it cannot be delivered, keep it for later.
void deliver(const String &payload) {
  Serial.println(payload);
  if (WiFi.status() == WL_CONNECTED) {
    int code = postJson(payload);
    if (code >= 200 && code < 300) { flushQueue(); return; }
    if (code >= 400 && code < 500) { Serial.println("Rejected by server, not queued"); return; }
  }
  enqueue(payload);
  Serial.println("Queued for later");
}

// ---------- Wi-Fi ----------
bool wifiConnect() {
  if (WiFi.status() == WL_CONNECTED) return true;
  if (lastWifiTryMs != 0 && millis() - lastWifiTryMs < WIFI_RETRY_MS) return false;
  lastWifiTryMs = millis();
  WiFi.mode(WIFI_STA);
  WiFi.disconnect(true, true);
  delay(200);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  unsigned long start = millis();
  while (WiFi.status() != WL_CONNECTED && millis() - start < 10000) delay(200);
  if (WiFi.status() == WL_CONNECTED) {
    Serial.printf("Wi-Fi OK, IP %s\n", WiFi.localIP().toString().c_str());
    return true;
  }
  Serial.println("Wi-Fi failed");
  return false;
}

void keepOnline() {
  static bool wasUp = false;
  bool up = wifiConnect();
  if (up && !wasUp) flushQueue();                       // just (re)connected: send what piled up
  wasUp = up;
}

void initCommon() {
  Serial.begin(115200);
  delay(300);
  if (!initQueue()) Serial.println("SPIFFS init failed (offline queue disabled)");
  initTime();
  wifiConnect();
}