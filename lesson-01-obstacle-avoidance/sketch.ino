#include <Arduino.h>
#include <Wire.h>
#include <WiFi.h>
#include <WebServer.h>
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>
#include <ESP32Servo.h>
#include "web_ui.h"

// --- Cấu hình Wi-Fi ---
// Trên Wokwi dùng mạng ảo "Wokwi-GUEST" (không mật khẩu, channel 6).
// Khi nạp mạch thật: đổi SSID/PASS sang Wi-Fi nhà bạn; nếu không kết nối được sau 6s sẽ tự phát AP "ESP32-Robot-AP".
constexpr char WIFI_SSID[] = "Wokwi-GUEST";
constexpr char WIFI_PASS[] = "";
constexpr int WIFI_CHANNEL = 6;
constexpr unsigned long WIFI_CONNECT_TIMEOUT_MS = 6000;

// --- Cấu hình chân (Pinout) ---
constexpr int PIN_TRIG = 5;
constexpr int PIN_ECHO = 18;
constexpr int PIN_SERVO_LEFT = 13;
constexpr int PIN_SERVO_RIGHT = 14;
constexpr int PIN_LED_GREEN = 26;
constexpr int PIN_LED_RED = 27;
constexpr int PIN_I2C_SDA = 21;
constexpr int PIN_I2C_SCL = 22;

// --- Cấu hình OLED ---
constexpr int SCREEN_WIDTH = 128;
constexpr int SCREEN_HEIGHT = 64;
Adafruit_SSD1306 display(SCREEN_WIDTH, SCREEN_HEIGHT, &Wire, -1);

// --- Ngưỡng khoảng cách & Thời gian (ms) ---
float distCriticalCm = 15.0f;
float distObstacleCm = 35.0f;
constexpr unsigned long SENSOR_INTERVAL_MS = 80;
constexpr unsigned long OLED_INTERVAL_MS = 150;
constexpr unsigned long REVERSE_DURATION_MS = 600;
constexpr unsigned long TURN_DURATION_MS = 700;

// --- Góc mô phỏng tốc độ bánh xe trên Servo (90 = dừng) ---
constexpr int SERVO_STOP = 90;
constexpr int LEFT_FWD = 150;
constexpr int LEFT_REV = 30;
// Bánh phải lắp đối xứng nên chiều quay ngược lại
constexpr int RIGHT_FWD = 30;
constexpr int RIGHT_REV = 150;

enum class ControlMode {
  AUTO,
  MANUAL
};

enum class RobotState {
  FORWARD,
  REVERSE,
  TURN_RIGHT,
  TURN_LEFT,
  STOPPED
};

Servo leftMotor;
Servo rightMotor;
WebServer server(80);

ControlMode currentMode = ControlMode::AUTO;
RobotState currentState = RobotState::FORWARD;
unsigned long stateEnteredAt = 0;
unsigned long lastSensorAt = 0;
unsigned long lastOledAt = 0;
float filteredDistanceCm = 100.0f;
String deviceIp = "0.0.0.0";

float readUltrasonicOnceCm() {
  digitalWrite(PIN_TRIG, LOW);
  delayMicroseconds(2);
  digitalWrite(PIN_TRIG, HIGH);
  delayMicroseconds(10);
  digitalWrite(PIN_TRIG, LOW);

  // Timeout 25ms (~4.3m) để tránh treo vòng lặp
  unsigned long duration = pulseIn(PIN_ECHO, HIGH, 25000);
  if (duration == 0) {
    return 400.0f;
  }
  return (duration * 0.0343f) * 0.5f;
}

float readFilteredDistanceCm() {
  float a = readUltrasonicOnceCm();
  float b = readUltrasonicOnceCm();
  float c = readUltrasonicOnceCm();

  // Bộ lọc trung vị 3 mẫu loại bỏ nhiễu gai
  if ((a <= b && b <= c) || (c <= b && b <= a)) return b;
  if ((b <= a && a <= c) || (c <= a && a <= b)) return a;
  return c;
}

void setMotors(int leftAngle, int rightAngle) {
  leftMotor.write(leftAngle);
  rightMotor.write(rightAngle);
}

void applyStateOutputs(RobotState state) {
  switch (state) {
    case RobotState::FORWARD:
      setMotors(LEFT_FWD, RIGHT_FWD);
      digitalWrite(PIN_LED_GREEN, HIGH);
      digitalWrite(PIN_LED_RED, LOW);
      break;
    case RobotState::REVERSE:
      setMotors(LEFT_REV, RIGHT_REV);
      digitalWrite(PIN_LED_GREEN, LOW);
      digitalWrite(PIN_LED_RED, HIGH);
      break;
    case RobotState::TURN_RIGHT:
      setMotors(LEFT_FWD, RIGHT_REV);
      digitalWrite(PIN_LED_GREEN, LOW);
      digitalWrite(PIN_LED_RED, HIGH);
      break;
    case RobotState::TURN_LEFT:
      setMotors(LEFT_REV, RIGHT_FWD);
      digitalWrite(PIN_LED_GREEN, LOW);
      digitalWrite(PIN_LED_RED, HIGH);
      break;
    case RobotState::STOPPED:
      setMotors(SERVO_STOP, SERVO_STOP);
      digitalWrite(PIN_LED_GREEN, LOW);
      digitalWrite(PIN_LED_RED, HIGH);
      break;
  }
}

void enterState(RobotState nextState, unsigned long now, bool force = false) {
  if (!force && currentState == nextState) return;
  currentState = nextState;
  stateEnteredAt = now;
  applyStateOutputs(currentState);
}

const char* stateToString(RobotState state) {
  switch (state) {
    case RobotState::FORWARD: return "FORWARD";
    case RobotState::REVERSE: return "REVERSE";
    case RobotState::TURN_RIGHT: return "TURN RIGHT";
    case RobotState::TURN_LEFT: return "TURN LEFT";
    case RobotState::STOPPED: return "STOPPED";
  }
  return "UNKNOWN";
}

const char* modeToString(ControlMode mode) {
  return mode == ControlMode::AUTO ? "AUTO" : "MANUAL";
}

void updateStateMachine(unsigned long now) {
  if (currentMode != ControlMode::AUTO) return;

  unsigned long elapsed = now - stateEnteredAt;

  switch (currentState) {
    case RobotState::FORWARD:
      if (filteredDistanceCm <= distCriticalCm) {
        enterState(RobotState::REVERSE, now);
      } else if (filteredDistanceCm <= distObstacleCm) {
        enterState(RobotState::TURN_RIGHT, now);
      }
      break;

    case RobotState::REVERSE:
      if (elapsed >= REVERSE_DURATION_MS) {
        enterState(RobotState::TURN_RIGHT, now);
      }
      break;

    case RobotState::TURN_RIGHT:
      if (elapsed >= TURN_DURATION_MS) {
        if (filteredDistanceCm <= distCriticalCm) {
          enterState(RobotState::REVERSE, now);
        } else if (filteredDistanceCm > distObstacleCm) {
          enterState(RobotState::FORWARD, now);
        } else {
          // Tiếp tục quay thêm một nhịp nếu vẫn còn vật cản
          stateEnteredAt = now;
        }
      }
      break;

    default:
      enterState(RobotState::FORWARD, now, true);
      break;
  }
}

void updateDisplay() {
  display.clearDisplay();
  display.setTextSize(1);
  display.setTextColor(SSD1306_WHITE);

  display.setCursor(0, 0);
  display.print(modeToString(currentMode));
  display.print(F(" | "));
  display.println(deviceIp);
  display.drawLine(0, 10, 127, 10, SSD1306_WHITE);

  display.setCursor(0, 16);
  display.print(F("State: "));
  display.println(stateToString(currentState));

  display.setCursor(0, 32);
  display.print(F("Dist : "));
  display.print(filteredDistanceCm, 1);
  display.println(F(" cm"));

  display.setCursor(0, 48);
  display.print(F("L/R  : "));
  display.print(leftMotor.read());
  display.print(F(" / "));
  display.println(rightMotor.read());

  display.display();
}

String buildStatusJson() {
  String json = "{";
  json += "\"mode\":\"" + String(modeToString(currentMode)) + "\",";
  json += "\"state\":\"" + String(stateToString(currentState)) + "\",";
  json += "\"dist\":" + String(filteredDistanceCm, 1) + ",";
  json += "\"left\":" + String(leftMotor.read()) + ",";
  json += "\"right\":" + String(rightMotor.read()) + ",";
  json += "\"crit\":" + String(distCriticalCm, 1) + ",";
  json += "\"obs\":" + String(distObstacleCm, 1) + ",";
  json += "\"ip\":\"" + deviceIp + "\"";
  json += "}";
  return json;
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

  server.on("/api/mode", HTTP_GET, []() {
    String mode = server.arg("set");
    if (mode == "MANUAL") {
      currentMode = ControlMode::MANUAL;
      enterState(RobotState::STOPPED, millis(), true);
    } else if (mode == "AUTO") {
      currentMode = ControlMode::AUTO;
      enterState(RobotState::FORWARD, millis(), true);
    }
    server.send(200, "application/json", buildStatusJson());
  });

  server.on("/api/cmd", HTTP_GET, []() {
    String dir = server.arg("dir");
    currentMode = ControlMode::MANUAL;
    unsigned long now = millis();
    if (dir == "FWD") enterState(RobotState::FORWARD, now, true);
    else if (dir == "REV") enterState(RobotState::REVERSE, now, true);
    else if (dir == "LEFT") enterState(RobotState::TURN_LEFT, now, true);
    else if (dir == "RIGHT") enterState(RobotState::TURN_RIGHT, now, true);
    else enterState(RobotState::STOPPED, now, true);

    server.send(200, "application/json", buildStatusJson());
  });

  server.on("/api/config", HTTP_GET, []() {
    float crit = server.arg("crit").toFloat();
    float obs = server.arg("obs").toFloat();
    if (crit >= 5.0f && obs <= 200.0f && crit < obs) {
      distCriticalCm = crit;
      distObstacleCm = obs;
    }
    server.send(200, "application/json", buildStatusJson());
  });

  server.begin();
  Serial.println(F("HTTP Web Server started on port 80"));
}

void setupWifi() {
  WiFi.mode(WIFI_STA);
  if (WIFI_CHANNEL > 0) {
    WiFi.begin(WIFI_SSID, WIFI_PASS, WIFI_CHANNEL);
  } else {
    WiFi.begin(WIFI_SSID, WIFI_PASS);
  }

  Serial.print(F("Connecting to WiFi "));
  Serial.print(WIFI_SSID);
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
    // Fallback sang AP mode nếu không có Wi-Fi (hữu ích khi dùng mạch thật ngoài trời)
    WiFi.mode(WIFI_AP);
    WiFi.softAP("ESP32-Robot-AP", "12345678");
    deviceIp = WiFi.softAPIP().toString();
    Serial.print(F("WiFi AP started! SSID: ESP32-Robot-AP | IP: "));
    Serial.println(deviceIp);
  }
}

void setup() {
  Serial.begin(115200);

  pinMode(PIN_TRIG, OUTPUT);
  pinMode(PIN_ECHO, INPUT);
  pinMode(PIN_LED_GREEN, OUTPUT);
  pinMode(PIN_LED_RED, OUTPUT);

  leftMotor.attach(PIN_SERVO_LEFT);
  rightMotor.attach(PIN_SERVO_RIGHT);
  setMotors(SERVO_STOP, SERVO_STOP);

  Wire.begin(PIN_I2C_SDA, PIN_I2C_SCL);
  if (!display.begin(SSD1306_SWITCHCAPVCC, 0x3C)) {
    Serial.println(F("Khong tim thay OLED SSD1306!"));
  }

  setupWifi();
  setupWebServer();

  enterState(RobotState::FORWARD, millis(), true);
}

void loop() {
  server.handleClient();

  unsigned long now = millis();

  if (now - lastSensorAt >= SENSOR_INTERVAL_MS) {
    lastSensorAt = now;
    filteredDistanceCm = readFilteredDistanceCm();
    updateStateMachine(now);

    Serial.print(F("Mode: "));
    Serial.print(modeToString(currentMode));
    Serial.print(F(" | Dist(cm): "));
    Serial.print(filteredDistanceCm, 1);
    Serial.print(F(" | State: "));
    Serial.println(stateToString(currentState));
  }

  if (now - lastOledAt >= OLED_INTERVAL_MS) {
    lastOledAt = now;
    updateDisplay();
  }
}
