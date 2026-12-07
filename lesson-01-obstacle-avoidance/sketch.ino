#include <Wire.h>
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>
#include <ESP32Servo.h>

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
constexpr float DIST_CRITICAL_CM = 15.0f;
constexpr float DIST_OBSTACLE_CM = 35.0f;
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

enum class RobotState {
  FORWARD,
  REVERSE,
  TURN_RIGHT
};

Servo leftMotor;
Servo rightMotor;

RobotState currentState = RobotState::FORWARD;
unsigned long stateEnteredAt = 0;
unsigned long lastSensorAt = 0;
unsigned long lastOledAt = 0;
float filteredDistanceCm = 100.0f;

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

void enterState(RobotState nextState, unsigned long now) {
  if (currentState == nextState) return;
  currentState = nextState;
  stateEnteredAt = now;

  switch (currentState) {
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
  }
}

const char* stateToString(RobotState state) {
  switch (state) {
    case RobotState::FORWARD: return "FORWARD";
    case RobotState::REVERSE: return "REVERSE";
    case RobotState::TURN_RIGHT: return "TURN RIGHT";
  }
  return "UNKNOWN";
}

void updateStateMachine(unsigned long now) {
  unsigned long elapsed = now - stateEnteredAt;

  switch (currentState) {
    case RobotState::FORWARD:
      if (filteredDistanceCm <= DIST_CRITICAL_CM) {
        enterState(RobotState::REVERSE, now);
      } else if (filteredDistanceCm <= DIST_OBSTACLE_CM) {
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
        if (filteredDistanceCm <= DIST_CRITICAL_CM) {
          enterState(RobotState::REVERSE, now);
        } else if (filteredDistanceCm > DIST_OBSTACLE_CM) {
          enterState(RobotState::FORWARD, now);
        } else {
          // Tiếp tục quay thêm một nhịp nếu vẫn còn vật cản
          stateEnteredAt = now;
        }
      }
      break;
  }
}

void updateDisplay() {
  display.clearDisplay();
  display.setTextSize(1);
  display.setTextColor(SSD1306_WHITE);

  display.setCursor(0, 0);
  display.println(F("ROBOT LESSON 01"));
  display.drawLine(0, 10, 127, 10, SSD1306_WHITE);

  display.setCursor(0, 18);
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

  enterState(RobotState::FORWARD, millis());
  // Đảm bảo đầu ra motor/LED được áp dụng ngay lần đầu khởi tạo
  setMotors(LEFT_FWD, RIGHT_FWD);
  digitalWrite(PIN_LED_GREEN, HIGH);
  digitalWrite(PIN_LED_RED, LOW);
}

void loop() {
  unsigned long now = millis();

  if (now - lastSensorAt >= SENSOR_INTERVAL_MS) {
    lastSensorAt = now;
    filteredDistanceCm = readFilteredDistanceCm();
    updateStateMachine(now);

    Serial.print(F("Dist(cm): "));
    Serial.print(filteredDistanceCm, 1);
    Serial.print(F(" | State: "));
    Serial.println(stateToString(currentState));
  }

  if (now - lastOledAt >= OLED_INTERVAL_MS) {
    lastOledAt = now;
    updateDisplay();
  }
}
