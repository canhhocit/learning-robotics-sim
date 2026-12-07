#include <Arduino.h>
#include <Wire.h>
#include <WiFi.h>
#include <WebServer.h>
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>
#include <ESP32Servo.h>
#include <math.h>
#include "web_ui.h"

// --- Cấu hình Wi-Fi ---
constexpr char WIFI_SSID[] = "Wokwi-GUEST";
constexpr char WIFI_PASS[] = "";
constexpr int WIFI_CHANNEL = 6;
constexpr unsigned long WIFI_CONNECT_TIMEOUT_MS = 6000;

// --- Cấu hình chân (Pinout) ---
constexpr int PIN_TRIG = 5;
constexpr int PIN_ECHO = 18;
constexpr int PIN_SERVO_LEFT = 13;
constexpr int PIN_SERVO_RIGHT = 14;
constexpr int PIN_BUZZER = 25;
constexpr int PIN_LED_GREEN = 26;
constexpr int PIN_LED_RED = 27;
constexpr int PIN_I2C_SDA = 21;
constexpr int PIN_I2C_SCL = 22;

// --- Cấu hình OLED ---
constexpr int SCREEN_WIDTH = 128;
constexpr int SCREEN_HEIGHT = 64;
Adafruit_SSD1306 display(SCREEN_WIDTH, SCREEN_HEIGHT, &Wire, -1);

// --- Thông số vận hành & Động học 2D (Dead Reckoning) ---
constexpr float OBSTACLE_PAUSE_CM = 20.0f;
constexpr float OBSTACLE_RESUME_CM = 25.0f;
constexpr unsigned long SENSOR_INTERVAL_MS = 80;
constexpr unsigned long KINEMATICS_INTERVAL_MS = 50;
constexpr unsigned long OLED_INTERVAL_MS = 180;
constexpr float LINEAR_SPEED_UNITS_PER_SEC = 28.0f;
constexpr float TURN_RATE_DEG_PER_SEC = 112.5f;  // ~800ms quay 90°

// --- Góc Servo (90 = dừng) ---
constexpr int SERVO_STOP = 90;
constexpr int LEFT_FWD = 150;
constexpr int LEFT_REV = 30;
constexpr int RIGHT_FWD = 30;
constexpr int RIGHT_REV = 150;

enum class ActionType {
  FWD,
  REV,
  LEFT,
  RIGHT,
  WAIT,
  BEEP
};

enum class MissionState {
  IDLE,
  RUNNING,
  PAUSED_OBS,
  COMPLETED
};

struct MissionStep {
  ActionType action;
  unsigned long durationMs;
};

constexpr int MAX_STEPS = 16;
MissionStep missionQueue[MAX_STEPS];
int totalSteps = 0;
int currentStepIdx = 0;
unsigned long stepStartedAt = 0;
unsigned long stepRemainingMs = 0;

MissionState missionState = MissionState::IDLE;
Servo leftMotor;
Servo rightMotor;
WebServer server(80);

unsigned long lastSensorAt = 0;
unsigned long lastKinematicsAt = 0;
unsigned long lastOledAt = 0;
float filteredDistanceCm = 100.0f;
String deviceIp = "0.0.0.0";

// Tọa độ 2D giả lập
float posX = 0.0f;
float posY = 0.0f;
float headingDeg = 90.0f;  // 90° = hướng lên trên bản đồ

float readUltrasonicOnceCm() {
  digitalWrite(PIN_TRIG, LOW);
  delayMicroseconds(2);
  digitalWrite(PIN_TRIG, HIGH);
  delayMicroseconds(10);
  digitalWrite(PIN_TRIG, LOW);

  unsigned long duration = pulseIn(PIN_ECHO, HIGH, 25000);
  if (duration == 0) return 400.0f;
  return (duration * 0.0343f) * 0.5f;
}

float readFilteredDistanceCm() {
  float a = readUltrasonicOnceCm();
  float b = readUltrasonicOnceCm();
  float c = readUltrasonicOnceCm();
  if ((a <= b && b <= c) || (c <= b && b <= a)) return b;
  if ((b <= a && a <= c) || (c <= a && a <= b)) return a;
  return c;
}

void setMotors(int leftAngle, int rightAngle) {
  leftMotor.write(leftAngle);
  rightMotor.write(rightAngle);
}

void applyActionOutputs(ActionType act) {
  switch (act) {
    case ActionType::FWD:
      setMotors(LEFT_FWD, RIGHT_FWD);
      digitalWrite(PIN_LED_GREEN, HIGH);
      digitalWrite(PIN_LED_RED, LOW);
      noTone(PIN_BUZZER);
      break;
    case ActionType::REV:
      setMotors(LEFT_REV, RIGHT_REV);
      digitalWrite(PIN_LED_GREEN, LOW);
      digitalWrite(PIN_LED_RED, HIGH);
      noTone(PIN_BUZZER);
      break;
    case ActionType::LEFT:
      setMotors(LEFT_REV, RIGHT_FWD);
      digitalWrite(PIN_LED_GREEN, HIGH);
      digitalWrite(PIN_LED_RED, LOW);
      noTone(PIN_BUZZER);
      break;
    case ActionType::RIGHT:
      setMotors(LEFT_FWD, RIGHT_REV);
      digitalWrite(PIN_LED_GREEN, HIGH);
      digitalWrite(PIN_LED_RED, LOW);
      noTone(PIN_BUZZER);
      break;
    case ActionType::WAIT:
      setMotors(SERVO_STOP, SERVO_STOP);
      digitalWrite(PIN_LED_GREEN, LOW);
      digitalWrite(PIN_LED_RED, LOW);
      noTone(PIN_BUZZER);
      break;
    case ActionType::BEEP:
      setMotors(SERVO_STOP, SERVO_STOP);
      digitalWrite(PIN_LED_GREEN, HIGH);
      digitalWrite(PIN_LED_RED, HIGH);
      tone(PIN_BUZZER, 1200);
      break;
  }
}

void stopAllOutputs(bool isComplete) {
  setMotors(SERVO_STOP, SERVO_STOP);
  noTone(PIN_BUZZER);
  digitalWrite(PIN_LED_GREEN, isComplete ? HIGH : LOW);
  digitalWrite(PIN_LED_RED, isComplete ? LOW : HIGH);
}

const char* stateToString(MissionState st) {
  switch (st) {
    case MissionState::IDLE: return "IDLE";
    case MissionState::RUNNING: return "RUNNING";
    case MissionState::PAUSED_OBS: return "PAUSED_OBS";
    case MissionState::COMPLETED: return "COMPLETED";
  }
  return "IDLE";
}

const char* actionToString(ActionType act) {
  switch (act) {
    case ActionType::FWD: return "FWD";
    case ActionType::REV: return "REV";
    case ActionType::LEFT: return "LEFT";
    case ActionType::RIGHT: return "RIGHT";
    case ActionType::WAIT: return "WAIT";
    case ActionType::BEEP: return "BEEP";
  }
  return "WAIT";
}

ActionType parseAction(const String& token) {
  if (token == "FWD") return ActionType::FWD;
  if (token == "REV") return ActionType::REV;
  if (token == "LEFT") return ActionType::LEFT;
  if (token == "RIGHT") return ActionType::RIGHT;
  if (token == "BEEP") return ActionType::BEEP;
  return ActionType::WAIT;
}

void startStep(int idx, unsigned long now) {
  currentStepIdx = idx;
  stepStartedAt = now;
  stepRemainingMs = missionQueue[idx].durationMs;
  applyActionOutputs(missionQueue[idx].action);
}

void updateKinematics(unsigned long now) {
  float dt = (now - lastKinematicsAt) / 1000.0f;
  lastKinematicsAt = now;

  if (missionState != MissionState::RUNNING || currentStepIdx >= totalSteps) return;

  ActionType act = missionQueue[currentStepIdx].action;
  float rad = headingDeg * PI / 180.0f;

  if (act == ActionType::FWD) {
    posX += LINEAR_SPEED_UNITS_PER_SEC * cosf(rad) * dt;
    posY += LINEAR_SPEED_UNITS_PER_SEC * sinf(rad) * dt;
  } else if (act == ActionType::REV) {
    posX -= LINEAR_SPEED_UNITS_PER_SEC * cosf(rad) * dt;
    posY -= LINEAR_SPEED_UNITS_PER_SEC * sinf(rad) * dt;
  } else if (act == ActionType::LEFT) {
    headingDeg += TURN_RATE_DEG_PER_SEC * dt;
  } else if (act == ActionType::RIGHT) {
    headingDeg -= TURN_RATE_DEG_PER_SEC * dt;
  }

  while (headingDeg >= 360.0f) headingDeg -= 360.0f;
  while (headingDeg < 0.0f) headingDeg += 360.0f;
}

void updateMissionExecutor(unsigned long now) {
  if (missionState == MissionState::RUNNING && currentStepIdx < totalSteps) {
    ActionType act = missionQueue[currentStepIdx].action;

    // Tạm dừng an toàn nếu đang tiến mà gặp vật cản gần
    if (act == ActionType::FWD && filteredDistanceCm <= OBSTACLE_PAUSE_CM) {
      unsigned long elapsed = now - stepStartedAt;
      stepRemainingMs = (elapsed < stepRemainingMs) ? (stepRemainingMs - elapsed) : 0;
      missionState = MissionState::PAUSED_OBS;
      setMotors(SERVO_STOP, SERVO_STOP);
      digitalWrite(PIN_LED_GREEN, LOW);
      digitalWrite(PIN_LED_RED, HIGH);
      tone(PIN_BUZZER, 800, 150);
      return;
    }

    if (now - stepStartedAt >= stepRemainingMs) {
      noTone(PIN_BUZZER);
      if (currentStepIdx + 1 < totalSteps) {
        startStep(currentStepIdx + 1, now);
      } else {
        missionState = MissionState::COMPLETED;
        stopAllOutputs(true);
      }
    }
  } else if (missionState == MissionState::PAUSED_OBS) {
    if (filteredDistanceCm > OBSTACLE_RESUME_CM) {
      missionState = MissionState::RUNNING;
      stepStartedAt = now;
      applyActionOutputs(missionQueue[currentStepIdx].action);
    }
  }
}

void updateDisplay() {
  display.clearDisplay();
  display.setTextSize(1);
  display.setTextColor(SSD1306_WHITE);

  display.setCursor(0, 0);
  display.println(deviceIp);
  display.drawLine(0, 10, 127, 10, SSD1306_WHITE);

  display.setCursor(0, 15);
  display.print(F("St: "));
  display.println(stateToString(missionState));

  display.setCursor(0, 28);
  display.print(F("Step: "));
  int dispStep = (missionState == MissionState::RUNNING || missionState == MissionState::PAUSED_OBS)
                   ? (currentStepIdx + 1)
                   : totalSteps;
  display.print(dispStep);
  display.print('/');
  display.print(totalSteps);
  if (currentStepIdx < totalSteps && missionState == MissionState::RUNNING) {
    display.print(' ');
    display.print(actionToString(missionQueue[currentStepIdx].action));
  }

  display.setCursor(0, 41);
  display.print(F("Dist: "));
  display.print(filteredDistanceCm, 1);
  display.println(F(" cm"));

  display.setCursor(0, 54);
  display.print(F("XY: "));
  display.print((int)posX);
  display.print(',');
  display.print((int)posY);
  display.print(F(" H:"));
  display.print((int)headingDeg);

  display.display();
}

String buildStatusJson() {
  int dispStep = (missionState == MissionState::RUNNING || missionState == MissionState::PAUSED_OBS)
                   ? (currentStepIdx + 1)
                   : (missionState == MissionState::COMPLETED ? totalSteps : 0);
  String actStr = (currentStepIdx < totalSteps) ? actionToString(missionQueue[currentStepIdx].action) : "NONE";

  String json = "{";
  json += "\"ip\":\"" + deviceIp + "\",";
  json += "\"state\":\"" + String(stateToString(missionState)) + "\",";
  json += "\"step\":" + String(dispStep) + ",";
  json += "\"total\":" + String(totalSteps) + ",";
  json += "\"action\":\"" + actStr + "\",";
  json += "\"dist\":" + String(filteredDistanceCm, 1) + ",";
  json += "\"x\":" + String(posX, 1) + ",";
  json += "\"y\":" + String(posY, 1) + ",";
  json += "\"heading\":" + String(headingDeg, 1);
  json += "}";
  return json;
}

void parseMissionPlan(const String& planStr) {
  totalSteps = 0;
  int start = 0;
  while (start < (int)planStr.length() && totalSteps < MAX_STEPS) {
    int comma = planStr.indexOf(',', start);
    String item = (comma == -1) ? planStr.substring(start) : planStr.substring(start, comma);
    int colon = item.indexOf(':');
    if (colon > 0) {
      String actStr = item.substring(0, colon);
      unsigned long dur = (unsigned long)item.substring(colon + 1).toInt();
      if (dur >= 100 && dur <= 15000) {
        missionQueue[totalSteps].action = parseAction(actStr);
        missionQueue[totalSteps].durationMs = dur;
        totalSteps++;
      }
    }
    if (comma == -1) break;
    start = comma + 1;
  }
}

void setupWebServer() {
  server.on("/", HTTP_GET, []() {
    server.send_P(200, "text/html", INDEX_HTML);
  });

  server.on("/favicon.ico", HTTP_GET, []() {
    server.send(204);
  });

  server.on("/api/status", HTTP_GET, []() {
    server.send(200, "application/json", buildStatusJson());
  });

  server.on("/api/mission", HTTP_GET, []() {
    String plan = server.arg("plan");
    parseMissionPlan(plan);
    if (totalSteps > 0) {
      missionState = MissionState::RUNNING;
      startStep(0, millis());
    } else {
      missionState = MissionState::IDLE;
      stopAllOutputs(false);
    }
    server.send(200, "application/json", buildStatusJson());
  });

  server.on("/api/stop", HTTP_GET, []() {
    missionState = MissionState::IDLE;
    stopAllOutputs(false);
    server.send(200, "application/json", buildStatusJson());
  });

  server.on("/api/reset_map", HTTP_GET, []() {
    posX = 0.0f;
    posY = 0.0f;
    headingDeg = 90.0f;
    server.send(200, "application/json", buildStatusJson());
  });

  server.begin();
  Serial.println(F("HTTP Web Server started on port 80"));
}

void setupWifi() {
  WiFi.mode(WIFI_STA);
  if (WIFI_CHANNEL > 0) WiFi.begin(WIFI_SSID, WIFI_PASS, WIFI_CHANNEL);
  else WiFi.begin(WIFI_SSID, WIFI_PASS);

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
    Serial.println(deviceIp);
  } else {
    WiFi.mode(WIFI_AP);
    WiFi.softAP("ESP32-Mission-AP", "12345678");
    deviceIp = WiFi.softAPIP().toString();
    Serial.print(F("WiFi AP started! IP: "));
    Serial.println(deviceIp);
  }
}

void setup() {
  Serial.begin(115200);

  pinMode(PIN_TRIG, OUTPUT);
  pinMode(PIN_ECHO, INPUT);
  pinMode(PIN_BUZZER, OUTPUT);
  pinMode(PIN_LED_GREEN, OUTPUT);
  pinMode(PIN_LED_RED, OUTPUT);

  leftMotor.attach(PIN_SERVO_LEFT);
  rightMotor.attach(PIN_SERVO_RIGHT);
  stopAllOutputs(false);

  Wire.begin(PIN_I2C_SDA, PIN_I2C_SCL);
  if (!display.begin(SSD1306_SWITCHCAPVCC, 0x3C)) {
    Serial.println(F("Khong tim thay OLED SSD1306!"));
  }

  setupWifi();
  setupWebServer();
  lastKinematicsAt = millis();
}

void loop() {
  server.handleClient();

  unsigned long now = millis();

  if (now - lastSensorAt >= SENSOR_INTERVAL_MS) {
    lastSensorAt = now;
    filteredDistanceCm = readFilteredDistanceCm();
  }

  if (now - lastKinematicsAt >= KINEMATICS_INTERVAL_MS) {
    updateKinematics(now);
  }

  updateMissionExecutor(now);

  if (now - lastOledAt >= OLED_INTERVAL_MS) {
    lastOledAt = now;
    updateDisplay();
  }
}
