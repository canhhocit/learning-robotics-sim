#include <Arduino.h>
#include <Wire.h>
#include <WiFi.h>
#include <WebServer.h>
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>
#include <ESP32Servo.h>

// Bài 3: Giá camera xoay 2 trục (pan/tilt) + cảm biến chuyển động PIR.
// ESP32 chỉ cung cấp REST API; Web dashboard + Telegram bot + webcam chạy ở bridge/ (Python).

// --- Cấu hình Wi-Fi ---
// Trên Wokwi dùng mạng ảo "Wokwi-GUEST". Mạch thật: đổi SSID/PASS, nếu không kết nối được sẽ tự phát AP.
constexpr char WIFI_SSID[] = "Wokwi-GUEST";
constexpr char WIFI_PASS[] = "";
constexpr int WIFI_CHANNEL = 6;
constexpr unsigned long WIFI_CONNECT_TIMEOUT_MS = 6000;

// --- Cấu hình chân (Pinout) ---
constexpr int PIN_SERVO_PAN = 13;
constexpr int PIN_SERVO_TILT = 14;
constexpr int PIN_PIR = 27;
constexpr int PIN_BUZZER = 25;
constexpr int PIN_LED_REC = 26;
constexpr int PIN_LED_MOTION = 33;
constexpr int PIN_I2C_SDA = 21;
constexpr int PIN_I2C_SCL = 22;

// --- Giới hạn góc & thời gian ---
constexpr int PAN_MIN = 0;
constexpr int PAN_MAX = 180;
constexpr int TILT_MIN = 20;
constexpr int TILT_MAX = 160;
constexpr int PAN_HOME = 90;
constexpr int TILT_HOME = 90;
constexpr unsigned long SERVO_STEP_INTERVAL_MS = 15;  // 1 độ / 15 ms ~ 66 độ/giây, chuyển động mượt
constexpr unsigned long PIR_DEBOUNCE_MS = 50;
constexpr unsigned long OLED_INTERVAL_MS = 200;

// --- OLED ---
constexpr int SCREEN_WIDTH = 128;
constexpr int SCREEN_HEIGHT = 64;
Adafruit_SSD1306 display(SCREEN_WIDTH, SCREEN_HEIGHT, &Wire, -1);

Servo panServo;
Servo tiltServo;
WebServer server(80);

int currentPan = PAN_HOME;
int currentTilt = TILT_HOME;
int targetPan = PAN_HOME;
int targetTilt = TILT_HOME;

bool camOn = false;
bool armed = true;
bool patrolOn = false;
int patrolDir = 1;
constexpr int PATROL_PAN_MIN = 20;
constexpr int PATROL_PAN_MAX = 160;
constexpr unsigned long PATROL_STEP_INTERVAL_MS = 45;
unsigned long lastPatrolAt = 0;

bool motionActive = false;
bool pirLastRaw = false;
unsigned long pirLastChangeAt = 0;
unsigned long motionCount = 0;
unsigned long lastMotionAt = 0;

unsigned long lastServoStepAt = 0;
unsigned long lastOledAt = 0;
String deviceIp = "0.0.0.0";

int clampInt(int value, int lo, int hi) {
  if (value < lo) return lo;
  if (value > hi) return hi;
  return value;
}

void updatePatrol(unsigned long now) {
  if (!patrolOn) return;
  if (now - lastPatrolAt < PATROL_STEP_INTERVAL_MS) return;
  lastPatrolAt = now;

  targetPan += patrolDir;
  if (targetPan >= PATROL_PAN_MAX) {
    targetPan = PATROL_PAN_MAX;
    patrolDir = -1;
  } else if (targetPan <= PATROL_PAN_MIN) {
    targetPan = PATROL_PAN_MIN;
    patrolDir = 1;
  }
}

void updateServos(unsigned long now) {
  if (now - lastServoStepAt < SERVO_STEP_INTERVAL_MS) return;
  lastServoStepAt = now;

  if (currentPan != targetPan) {
    currentPan += (targetPan > currentPan) ? 1 : -1;
    panServo.write(currentPan);
  }
  if (currentTilt != targetTilt) {
    currentTilt += (targetTilt > currentTilt) ? 1 : -1;
    tiltServo.write(currentTilt);
  }
}

void updateMotionSensor(unsigned long now) {
  bool raw = digitalRead(PIN_PIR) == HIGH;
  if (raw != pirLastRaw) {
    pirLastRaw = raw;
    pirLastChangeAt = now;
  }
  if (now - pirLastChangeAt < PIR_DEBOUNCE_MS || raw == motionActive) return;

  motionActive = raw;
  digitalWrite(PIN_LED_MOTION, motionActive ? HIGH : LOW);

  if (motionActive) {
    motionCount++;
    lastMotionAt = now;
    if (patrolOn) {
      // Khóa góc tại vị trí phát hiện chuyển động khi đang tuần tra
      patrolOn = false;
    }
    Serial.print(F("Motion detected #"));
    Serial.println(motionCount);
    if (armed) {
      tone(PIN_BUZZER, 1500, 200);
    }
  }
}

void updateDisplay() {
  char line[32];
  display.clearDisplay();
  display.setTextSize(1);
  display.setTextColor(SSD1306_WHITE);

  display.setCursor(0, 0);
  display.println(deviceIp);
  display.drawLine(0, 10, 127, 10, SSD1306_WHITE);

  display.setCursor(0, 15);
  snprintf(line, sizeof(line), "Pan:%3d  Tilt:%3d", currentPan, currentTilt);
  display.println(line);

  display.setCursor(0, 28);
  snprintf(line, sizeof(line), "CAM:%s ARM:%s %s", camOn ? "ON" : "OF", armed ? "ON" : "OF", patrolOn ? "PAT" : "");
  display.println(line);

  display.setCursor(0, 41);
  snprintf(line, sizeof(line), "Motion: #%lu", motionCount);
  display.println(line);

  display.setCursor(0, 54);
  display.println(motionActive ? "!! MOTION ACTIVE !!" : "Idle");

  display.display();
}

String buildStatusJson() {
  unsigned long now = millis();
  long lastAgo = (motionCount == 0) ? -1 : (long)(now - lastMotionAt);

  String json = "{";
  json += "\"ip\":\"" + deviceIp + "\",";
  json += "\"pan\":" + String(currentPan) + ",";
  json += "\"tilt\":" + String(currentTilt) + ",";
  json += "\"targetPan\":" + String(targetPan) + ",";
  json += "\"targetTilt\":" + String(targetTilt) + ",";
  json += "\"camOn\":" + String(camOn ? "true" : "false") + ",";
  json += "\"armed\":" + String(armed ? "true" : "false") + ",";
  json += "\"patrol\":" + String(patrolOn ? "true" : "false") + ",";
  json += "\"motion\":" + String(motionActive ? "true" : "false") + ",";
  json += "\"motionSeq\":" + String(motionCount) + ",";
  json += "\"motionCount\":" + String(motionCount) + ",";
  json += "\"lastMotionAgoMs\":" + String(lastAgo) + ",";
  json += "\"uptimeMs\":" + String(now);
  json += "}";
  return json;
}

void sendStatus() {
  server.send(200, "application/json", buildStatusJson());
}

bool argIsOn(const char* name) {
  String v = server.arg(name);
  return v == "1" || v == "true" || v == "on";
}

void setupWebServer() {
  server.on("/", HTTP_GET, []() {
    server.send(200, "text/plain",
                "ESP32 Pan/Tilt Camera API\n"
                "GET /api/status | /api/move?pan=&tilt=&dpan=&dtilt= | /api/center | /api/cam?on=1 | /api/arm?on=1\n"
                "Dashboard: chay bridge/app.py roi mo http://localhost:5000\n");
  });

  server.on("/favicon.ico", HTTP_GET, []() { server.send(204); });

  server.on("/api/status", HTTP_GET, sendStatus);

  server.on("/api/move", HTTP_GET, []() {
    patrolOn = false;
    if (server.hasArg("pan")) targetPan = server.arg("pan").toInt();
    if (server.hasArg("tilt")) targetTilt = server.arg("tilt").toInt();
    if (server.hasArg("dpan")) targetPan += server.arg("dpan").toInt();
    if (server.hasArg("dtilt")) targetTilt += server.arg("dtilt").toInt();
    targetPan = clampInt(targetPan, PAN_MIN, PAN_MAX);
    targetTilt = clampInt(targetTilt, TILT_MIN, TILT_MAX);
    sendStatus();
  });

  server.on("/api/center", HTTP_GET, []() {
    patrolOn = false;
    targetPan = PAN_HOME;
    targetTilt = TILT_HOME;
    sendStatus();
  });

  server.on("/api/patrol", HTTP_GET, []() {
    patrolOn = argIsOn("on");
    sendStatus();
  });

  server.on("/api/beep", HTTP_GET, []() {
    int ms = server.hasArg("ms") ? clampInt(server.arg("ms").toInt(), 50, 1500) : 250;
    if (armed) {
      tone(PIN_BUZZER, 1500, ms);
    }
    sendStatus();
  });

  server.on("/api/cam", HTTP_GET, []() {
    camOn = argIsOn("on");
    digitalWrite(PIN_LED_REC, camOn ? HIGH : LOW);
    sendStatus();
  });

  server.on("/api/arm", HTTP_GET, []() {
    armed = argIsOn("on");
    if (!armed) noTone(PIN_BUZZER);
    sendStatus();
  });

  server.onNotFound([]() {
    server.send(404, "application/json", "{\"error\":\"not found\"}");
  });

  server.begin();
  Serial.println(F("HTTP API started on port 80"));
}

void setupWifi() {
  WiFi.mode(WIFI_STA);
  if (WIFI_CHANNEL > 0) {
    WiFi.begin(WIFI_SSID, WIFI_PASS, WIFI_CHANNEL);
  } else {
    WiFi.begin(WIFI_SSID, WIFI_PASS);
  }

  Serial.print(F("Connecting WiFi "));
  unsigned long startAt = millis();
  while (WiFi.status() != WL_CONNECTED && millis() - startAt < WIFI_CONNECT_TIMEOUT_MS) {
    delay(250);
    Serial.print('.');
  }
  Serial.println();

  if (WiFi.status() == WL_CONNECTED) {
    deviceIp = WiFi.localIP().toString();
    Serial.print(F("WiFi connected! IP: "));
  } else {
    WiFi.mode(WIFI_AP);
    WiFi.softAP("ESP32-Cam-AP", "12345678");
    deviceIp = WiFi.softAPIP().toString();
    Serial.print(F("WiFi AP started (ESP32-Cam-AP)! IP: "));
  }
  Serial.println(deviceIp);
}

void setup() {
  Serial.begin(115200);

  pinMode(PIN_PIR, INPUT);
  pinMode(PIN_BUZZER, OUTPUT);
  pinMode(PIN_LED_REC, OUTPUT);
  pinMode(PIN_LED_MOTION, OUTPUT);
  digitalWrite(PIN_LED_REC, LOW);
  digitalWrite(PIN_LED_MOTION, LOW);

  panServo.attach(PIN_SERVO_PAN);
  tiltServo.attach(PIN_SERVO_TILT);
  panServo.write(currentPan);
  tiltServo.write(currentTilt);

  Wire.begin(PIN_I2C_SDA, PIN_I2C_SCL);
  if (!display.begin(SSD1306_SWITCHCAPVCC, 0x3C)) {
    Serial.println(F("Khong tim thay OLED SSD1306!"));
  }

  setupWifi();
  setupWebServer();
}

void loop() {
  server.handleClient();

  unsigned long now = millis();
  updatePatrol(now);
  updateServos(now);
  updateMotionSensor(now);

  if (now - lastOledAt >= OLED_INTERVAL_MS) {
    lastOledAt = now;
    updateDisplay();
  }
}
