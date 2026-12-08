/*
 * Bài 4: Mini Care & Safety Rover (ESP32 Firmware - Wokwi)
 *
 * Phần cứng mô phỏng:
 *   - 2x Servo bánh xe (GPIO 13 trái, GPIO 14 phải)
 *   - HC-SR04 quét vật cản thấp dưới sàn (TRIG GPIO 5, ECHO GPIO 18)
 *   - PIR phát hiện người dậy / đi ngang qua (GPIO 27)
 *   - LDR cảm biến ánh sáng ngày/đêm (AO GPIO 34)
 *   - 2x Nút bấm lớn cho người lớn tuổi:
 *       + Kiểm tra nhà (GPIO 32)
 *       + Dẫn đường đêm (GPIO 19)
 *   - LED đèn soi sàn dịu (GPIO 26)
 *   - Buzzer báo hiệu ngắn (GPIO 25)
 *   - OLED SSD1306 128x64 I2C (SDA 21, SCL 22, 0x3C)
 *
 * REST API (Port 80 -> localhost:8180):
 *   - GET /api/status
 *   - GET /api/drive?cmd=FWD|REV|LEFT|RIGHT|STOP
 *   - GET /api/light?on=1|0
 *   - GET /api/oled?face=idle|happy|listening|escort|alert&text=...
 *   - GET /api/beep?ms=150&freq=1500
 */

#include <Arduino.h>
#include <WiFi.h>
#include <WebServer.h>
#include <Wire.h>
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>
#include <ESP32Servo.h>

// ===================== CẤU HÌNH WI-FI =====================
const char* WIFI_SSID = "Wokwi-GUEST";
const char* WIFI_PASS = "";

// ===================== CHÂN PHẦN CỨNG =====================
static const int PIN_SERVO_LEFT  = 13;
static const int PIN_SERVO_RIGHT = 14;
static const int PIN_TRIG        = 5;
static const int PIN_ECHO        = 18;
static const int PIN_PIR         = 27;
static const int PIN_LDR         = 34;
static const int PIN_LED_LIGHT   = 26;
static const int PIN_BUZZER      = 25;
static const int PIN_BTN_INSPECT = 32;
static const int PIN_BTN_ESCORT  = 19;

// Ngưỡng tối của cảm biến LDR trên Wokwi (AO tăng khi tối, 0..4095)
static const int LDR_NIGHT_THRESHOLD = 2200;
// Ngưỡng dừng khẩn cấp khi phát hiện vật cản dưới sàn (cm)
static const int OBSTACLE_STOP_CM    = 25;

// ===================== ĐỐI TƯỢNG ==========================
WebServer server(80);
Adafruit_SSD1306 display(128, 64, &Wire, -1);
Servo servoLeft;
Servo servoRight;

// ===================== TRẠNG THÁI =========================
String driveCmd     = "STOP";
bool   obstacleStop = false;
int    distanceCm   = 120;

bool          pirState      = false;
bool          pirRawLast    = false;
unsigned long pirChangedMs  = 0;
unsigned long pirSeq        = 0;

int  ldrRaw  = 1000;
bool isNight = false;

bool lightOn = false;

// IMU MPU6050 (I2C 0x68) & Encoder ảo tích lũy theo chuyển động Servo
float         imuYawDeg     = 0.0f;
unsigned long lastImuMs     = 0;
long          encoderTicks  = 0;
unsigned long lastEncMs     = 0;

String oledFace = "idle";
String oledText = "SAN SANG";

// Nút bấm vật lý (INPUT_PULLUP: nhấn = LOW)
struct ButtonState {
  int           pin;
  bool          stableState;
  bool          lastRaw;
  unsigned long changedMs;
  unsigned long seq;
};

ButtonState btnInspect = { PIN_BTN_INSPECT, HIGH, HIGH, 0, 0 };
ButtonState btnEscort  = { PIN_BTN_ESCORT,  HIGH, HIGH, 0, 0 };

// Buzzer không chặn
bool          buzzerActive = false;
unsigned long buzzerOffMs  = 0;

// Timer nhiệm vụ
unsigned long lastUltrasonicMs = 0;
unsigned long lastLdrMs        = 0;
unsigned long lastOledMs       = 0;
bool          blinkPhase       = false;
unsigned long lastBlinkMs      = 0;

// ===================== ĐIỀU KHIỂN ĐỘNG CƠ =================
void applyMotors(const String& cmd) {
  if (cmd == "FWD") {
    servoLeft.write(145);
    servoRight.write(35);
  } else if (cmd == "REV") {
    servoLeft.write(35);
    servoRight.write(145);
  } else if (cmd == "LEFT") {
    servoLeft.write(45);
    servoRight.write(45);
  } else if (cmd == "RIGHT") {
    servoLeft.write(135);
    servoRight.write(135);
  } else {
    servoLeft.write(90);
    servoRight.write(90);
  }
}

void triggerBeep(int ms, int freq) {
  ms   = constrain(ms, 40, 1500);
  freq = constrain(freq, 300, 4000);
  tone(PIN_BUZZER, freq);
  buzzerActive = true;
  buzzerOffMs  = millis() + (unsigned long)ms;
}

void setLight(bool on) {
  lightOn = on;
  digitalWrite(PIN_LED_LIGHT, lightOn ? HIGH : LOW);
}

// ===================== CẢM BIẾN ===========================
int readUltrasonicCm() {
  digitalWrite(PIN_TRIG, LOW);
  delayMicroseconds(2);
  digitalWrite(PIN_TRIG, HIGH);
  delayMicroseconds(10);
  digitalWrite(PIN_TRIG, LOW);

  unsigned long duration = pulseIn(PIN_ECHO, HIGH, 20000UL);
  if (duration == 0) return 200;
  int cm = (int)(duration * 0.0343 / 2.0);
  return constrain(cm, 2, 400);
}

void updateButton(ButtonState& btn, unsigned long now) {
  bool raw = digitalRead(btn.pin);
  if (raw != btn.lastRaw) {
    btn.lastRaw   = raw;
    btn.changedMs = now;
  }
  if ((now - btn.changedMs) >= 40 && raw != btn.stableState) {
    btn.stableState = raw;
    if (btn.stableState == LOW) {
      btn.seq++;
      triggerBeep(80, 1800);
    }
  }
}

void updateSensors(unsigned long now) {
  // 1. Siêu âm HC-SR04 (mỗi 80 ms)
  if (now - lastUltrasonicMs >= 80) {
    lastUltrasonicMs = now;
    distanceCm       = readUltrasonicCm();

    bool hit = (distanceCm <= OBSTACLE_STOP_CM);
    if (hit && driveCmd == "FWD") {
      if (!obstacleStop) {
        obstacleStop = true;
        applyMotors("STOP");
        triggerBeep(180, 1200);
      }
    } else if (!hit && obstacleStop) {
      obstacleStop = false;
      applyMotors(driveCmd);
    }
  }

  // 2. Cảm biến PIR (debounce 50 ms)
  bool pirRaw = (digitalRead(PIN_PIR) == HIGH);
  if (pirRaw != pirRawLast) {
    pirRawLast   = pirRaw;
    pirChangedMs = now;
  }
  if ((now - pirChangedMs) >= 50 && pirRaw != pirState) {
    pirState = pirRaw;
    if (pirState) {
      pirSeq++;
    }
  }

  // 3. Cảm biến ánh sáng LDR (mỗi 250 ms)
  if (now - lastLdrMs >= 250) {
    lastLdrMs = now;
    int sample = analogRead(PIN_LDR);
    ldrRaw     = (ldrRaw * 3 + sample) / 4;
    isNight    = (ldrRaw >= LDR_NIGHT_THRESHOLD);
  }

  // 4. Hai nút bấm lớn cho người lớn tuổi
  updateButton(btnInspect, now);
  updateButton(btnEscort, now);

  // 5. Đọc IMU MPU6050 (Gyro Z) mỗi 50 ms để tính góc quay Yaw
  if (now - lastImuMs >= 50) {
    float dt = (now - lastImuMs) / 1000.0f;
    lastImuMs = now;
    Wire.beginTransmission(0x68);
    Wire.write(0x47); // GYRO_ZOUT_H
    if (Wire.endTransmission(false) == 0 && Wire.requestFrom((uint8_t)0x68, (uint8_t)2) == 2) {
      int16_t gzRaw = (Wire.read() << 8) | Wire.read();
      float gzDegPerSec = gzRaw / 131.0f;
      if (fabs(gzDegPerSec) > 1.5f) {
        imuYawDeg += gzDegPerSec * dt;
        while (imuYawDeg >= 360.0f) imuYawDeg -= 360.0f;
        while (imuYawDeg < 0.0f) imuYawDeg += 360.0f;
      }
    }
  }

  // 6. Đếm xung Encoder ảo theo trạng thái chạy bánh xe (mỗi 100 ms)
  if (now - lastEncMs >= 100) {
    lastEncMs = now;
    if (!obstacleStop && (driveCmd == "FWD" || driveCmd == "REV")) {
      encoderTicks += (driveCmd == "FWD") ? 4 : -4;
    }
  }

  // 7. Tắt Buzzer khi hết thời gian
  if (buzzerActive && (long)(now - buzzerOffMs) >= 0) {
    noTone(PIN_BUZZER);
    buzzerActive = false;
  }
}

// ===================== MÀN HÌNH OLED BIỂU CẢM =============
void drawEyes(const String& face, bool blink) {
  int lx = 40, rx = 88, y = 20;

  if (face == "alert") {
    // Mắt chữ X / cảnh báo vật cản
    display.drawLine(lx - 8, y - 8, lx + 8, y + 8, SSD1306_WHITE);
    display.drawLine(lx + 8, y - 8, lx - 8, y + 8, SSD1306_WHITE);
    display.drawLine(rx - 8, y - 8, rx + 8, y + 8, SSD1306_WHITE);
    display.drawLine(rx + 8, y - 8, rx - 8, y + 8, SSD1306_WHITE);
    display.drawRect(52, 34, 24, 6, SSD1306_WHITE);
    return;
  }

  if (blink && face != "listening") {
    display.fillRect(lx - 10, y - 1, 20, 3, SSD1306_WHITE);
    display.fillRect(rx - 10, y - 1, 20, 3, SSD1306_WHITE);
  } else if (face == "happy") {
    // Mắt cong vui vẻ
    display.drawCircle(lx, y + 4, 10, SSD1306_WHITE);
    display.fillRect(lx - 11, y + 4, 22, 12, SSD1306_BLACK);
    display.drawCircle(rx, y + 4, 10, SSD1306_WHITE);
    display.fillRect(rx - 11, y + 4, 22, 12, SSD1306_BLACK);
  } else if (face == "listening") {
    // Mắt tròn to chăm chú lắng nghe
    display.drawCircle(lx, y, 11, SSD1306_WHITE);
    display.fillCircle(lx, y, 5, SSD1306_WHITE);
    display.drawCircle(rx, y, 11, SSD1306_WHITE);
    display.fillCircle(rx, y, 5, SSD1306_WHITE);
  } else if (face == "escort") {
    // Mắt dẫn đường ban đêm
    display.fillRoundRect(lx - 10, y - 6, 20, 12, 4, SSD1306_WHITE);
    display.fillRoundRect(rx - 10, y - 6, 20, 12, 4, SSD1306_WHITE);
    display.fillCircle(lx + 2, y, 3, SSD1306_BLACK);
    display.fillCircle(rx + 2, y, 3, SSD1306_BLACK);
  } else {
    // Idle mặc định
    display.fillRoundRect(lx - 9, y - 8, 18, 16, 4, SSD1306_WHITE);
    display.fillRoundRect(rx - 9, y - 8, 18, 16, 4, SSD1306_WHITE);
  }

  // Miệng nhỏ
  if (face == "happy" || face == "escort") {
    display.drawLine(56, 35, 64, 38, SSD1306_WHITE);
    display.drawLine(64, 38, 72, 35, SSD1306_WHITE);
  } else if (face == "listening") {
    display.drawCircle(64, 36, 3, SSD1306_WHITE);
  } else {
    display.drawLine(58, 36, 70, 36, SSD1306_WHITE);
  }
}

void updateOled(unsigned long now) {
  if (now - lastBlinkMs >= (blinkPhase ? 180UL : 2600UL)) {
    lastBlinkMs = now;
    blinkPhase  = !blinkPhase;
  }

  if (now - lastOledMs < 180) return;
  lastOledMs = now;

  display.clearDisplay();
  display.setTextColor(SSD1306_WHITE);

  // Thanh trên cùng: Trạng thái Ngày/Đêm + Khoảng cách + Đèn
  display.setTextSize(1);
  display.setCursor(0, 0);
  display.print(isNight ? "DEM" : "NGAY");
  display.print(" ");
  display.print(distanceCm);
  display.print("cm");
  if (lightOn) {
    display.setCursor(92, 0);
    display.print("[DEN]");
  }

  // Biểu cảm mắt ở giữa
  String effectiveFace = obstacleStop ? "alert" : oledFace;
  drawEyes(effectiveFace, blinkPhase);

  // Dòng chữ trạng thái lớn ở dưới
  display.setTextSize(1);
  display.setCursor(0, 46);
  if (obstacleStop) {
    display.print("VAT CAN! DUNG LAI");
  } else {
    display.print(oledText.substring(0, 21));
  }

  display.setCursor(0, 56);
  display.print("IP:");
  display.print(WiFi.localIP().toString());
  display.display();
}

// ===================== HTTP REST API ======================
String jsonEscape(const String& s) {
  String out = "";
  for (size_t i = 0; i < s.length(); i++) {
    char c = s[i];
    if (c == '"' || c == '\\') out += '\\';
    out += c;
  }
  return out;
}

void sendStatusJson() {
  String json = "{";
  json += "\"ip\":\"" + WiFi.localIP().toString() + "\",";
  json += "\"driveCmd\":\"" + driveCmd + "\",";
  json += "\"obstacle\":" + String(obstacleStop ? "true" : "false") + ",";
  json += "\"distanceCm\":" + String(distanceCm) + ",";
  json += "\"pir\":" + String(pirState ? "true" : "false") + ",";
  json += "\"pirSeq\":" + String(pirSeq) + ",";
  json += "\"ldrRaw\":" + String(ldrRaw) + ",";
  json += "\"isNight\":" + String(isNight ? "true" : "false") + ",";
  json += "\"lightOn\":" + String(lightOn ? "true" : "false") + ",";
  json += "\"face\":\"" + jsonEscape(oledFace) + "\",";
  json += "\"statusText\":\"" + jsonEscape(oledText) + "\",";
  json += "\"btnInspectSeq\":" + String(btnInspect.seq) + ",";
  json += "\"btnEscortSeq\":" + String(btnEscort.seq) + ",";
  json += "\"imuYawDeg\":" + String(imuYawDeg, 1) + ",";
  json += "\"encoderTicks\":" + String(encoderTicks) + ",";
  json += "\"uptimeMs\":" + String(millis());
  json += "}";
  server.send(200, "application/json", json);
}

void handleDrive() {
  if (server.hasArg("cmd")) {
    String cmd = server.arg("cmd");
    cmd.toUpperCase();
    if (cmd == "FWD" || cmd == "REV" || cmd == "LEFT" || cmd == "RIGHT" || cmd == "STOP") {
      driveCmd = cmd;
      if (driveCmd == "FWD" && distanceCm <= OBSTACLE_STOP_CM) {
        obstacleStop = true;
        applyMotors("STOP");
      } else {
        obstacleStop = false;
        applyMotors(driveCmd);
      }
    }
  }
  sendStatusJson();
}

void handleLight() {
  if (server.hasArg("on")) {
    setLight(server.arg("on") == "1");
  }
  sendStatusJson();
}

void handleOled() {
  if (server.hasArg("face")) {
    oledFace = server.arg("face");
  }
  if (server.hasArg("text")) {
    oledText = server.arg("text");
  }
  sendStatusJson();
}

void handleBeep() {
  int ms   = server.hasArg("ms") ? server.arg("ms").toInt() : 150;
  int freq = server.hasArg("freq") ? server.arg("freq").toInt() : 1500;
  triggerBeep(ms, freq);
  sendStatusJson();
}

// ===================== SETUP & LOOP =======================
void setup() {
  Serial.begin(115200);

  pinMode(PIN_TRIG, OUTPUT);
  pinMode(PIN_ECHO, INPUT);
  pinMode(PIN_PIR, INPUT);
  pinMode(PIN_LDR, INPUT);
  pinMode(PIN_LED_LIGHT, OUTPUT);
  pinMode(PIN_BUZZER, OUTPUT);
  pinMode(PIN_BTN_INSPECT, INPUT_PULLUP);
  pinMode(PIN_BTN_ESCORT, INPUT_PULLUP);

  setLight(false);

  servoLeft.attach(PIN_SERVO_LEFT);
  servoRight.attach(PIN_SERVO_RIGHT);
  applyMotors("STOP");

  Wire.begin(21, 22);
  // Đánh thức MPU6050 tại địa chỉ I2C 0x68
  Wire.beginTransmission(0x68);
  Wire.write(0x6B);
  Wire.write(0);
  Wire.endTransmission(true);

  if (!display.begin(SSD1306_SWITCHCAPVCC, 0x3C)) {
    Serial.println("OLED init failed!");
  } else {
    display.clearDisplay();
    display.setTextSize(1);
    display.setTextColor(SSD1306_WHITE);
    display.setCursor(0, 20);
    display.println("Dang ket noi WiFi...");
    display.display();
  }

  WiFi.begin(WIFI_SSID, WIFI_PASS);
  while (WiFi.status() != WL_CONNECTED) {
    delay(250);
    Serial.print(".");
  }
  Serial.println("\nWiFi connected! IP: " + WiFi.localIP().toString());

  server.on("/api/status", HTTP_GET, sendStatusJson);
  server.on("/api/drive",  HTTP_GET, handleDrive);
  server.on("/api/light",  HTTP_GET, handleLight);
  server.on("/api/oled",   HTTP_GET, handleOled);
  server.on("/api/beep",   HTTP_GET, handleBeep);
  server.begin();
  Serial.println("HTTP API started on port 80");
}

void loop() {
  unsigned long now = millis();
  server.handleClient();
  updateSensors(now);
  updateOled(now);
}
