/*
 * 双摇杆 + 双按键 串口固件 —— Arduino Uno（双人同屏对战用）
 * ============================================================
 * 和 joystick2.ino 的区别：每人多一个"大按键"（冲刺/闪避键），
 * 串口每行从 6 个数字变成 8 个数字。
 *
 * 接线（每个摇杆模块有 5 个脚：VCC / GND / VRX / VRY / SW）
 * ------------------------------------------------------------
 * 玩家1 摇杆:
 *     VCC -> 5V
 *     GND -> GND   (两个摇杆必须共地，插同一排 GND)
 *     VRX -> A0    左右
 *     VRY -> A1    上下
 *     SW  -> D7    摇杆按下 = 攻击键（模块自带上拉？没有！这里用 INPUT_PULLUP）
 * 玩家1 大按键（12x12 轻触 / 30mm 街机按键都行，两脚常开）:
 *     一脚 -> D2
 *     另一脚 -> GND      ← 千万不要接到 5V
 *
 * 玩家2 摇杆:
 *     VCC -> 5V
 *     GND -> GND
 *     VRX -> A2
 *     VRY -> A3
 *     SW  -> D8
 * 玩家2 大按键:
 *     一脚 -> D3
 *     另一脚 -> GND
 *
 * 注意:
 *   - 不要用 D0 / D1，这两个口是串口，会被占用。
 *   - 按键用 INPUT_PULLUP，所以"按下 = LOW = 0"，不用外接电阻。
 *   - 杜邦线尽量短；线太松是课堂上最常见的故障，插完拉一拉确认。
 *
 * 串口: 115200, 8N1
 * 输出: 每 20ms(50Hz) 一行  ->  x1,y1,b1,a1,x2,y2,b2,a2
 *   x,y : 0..1023 原始模拟量, 居中约 512
 *   b   : 摇杆自带按键   1 = 松开, 0 = 按下
 *   a   : 外接大按键     1 = 松开, 0 = 按下
 * 上电后先发一行 "#JOY3" 作为握手标志（Python 端会自动识别 6 字段 / 8 字段）。
 */

const uint8_t PIN_VRX1 = A0;
const uint8_t PIN_VRY1 = A1;
const uint8_t PIN_SW1  = 7;
const uint8_t PIN_BTN1 = 2;   // 外接大按键（玩家1）

const uint8_t PIN_VRX2 = A2;
const uint8_t PIN_VRY2 = A3;
const uint8_t PIN_SW2  = 8;
const uint8_t PIN_BTN2 = 3;   // 外接大按键（玩家2）

const unsigned long SAMPLE_INTERVAL_MS = 20;  // 50Hz，想更灵敏可以改 15
const uint8_t OVERSAMPLE = 4;                 // 每个通道采 4 次取平均，抗抖动

/* ------------------------------------------------------------------ */
/* 读模拟口：叠加几次求平均，摇杆值会更稳（搓招更容易识别）           */
uint16_t readAverage(uint8_t pin) {
  uint32_t sum = 0;
  for (uint8_t i = 0; i < OVERSAMPLE; i++) {
    sum += analogRead(pin);
    delayMicroseconds(200);
  }
  return (uint16_t)(sum / OVERSAMPLE);
}

/* 简单消抖：连续读两次，两次一样才认。20ms 采样一次，效果足够。 */
uint8_t readButton(uint8_t pin) {
  uint8_t first = digitalRead(pin);
  delayMicroseconds(400);
  uint8_t second = digitalRead(pin);
  if (first != second) return 1;      // 状态不稳，当作松开（不会误触）
  return (first == LOW) ? 0 : 1;      // 0 = 按下, 1 = 松开
}

void setup() {
  pinMode(PIN_SW1,  INPUT_PULLUP);
  pinMode(PIN_SW2,  INPUT_PULLUP);
  pinMode(PIN_BTN1, INPUT_PULLUP);
  pinMode(PIN_BTN2, INPUT_PULLUP);

  Serial.begin(115200);
  delay(50);
  Serial.println(F("#JOY3"));
}

void loop() {
  static unsigned long nextSample = 0;

  unsigned long now = millis();
  if ((long)(now - nextSample) < 0) return;
  nextSample = now + SAMPLE_INTERVAL_MS;

  uint16_t x1 = readAverage(PIN_VRX1);
  uint16_t y1 = readAverage(PIN_VRY1);
  uint8_t  b1 = readButton(PIN_SW1);
  uint8_t  a1 = readButton(PIN_BTN1);

  uint16_t x2 = readAverage(PIN_VRX2);
  uint16_t y2 = readAverage(PIN_VRY2);
  uint8_t  b2 = readButton(PIN_SW2);
  uint8_t  a2 = readButton(PIN_BTN2);

  Serial.print(x1);  Serial.print(',');
  Serial.print(y1);  Serial.print(',');
  Serial.print(b1);  Serial.print(',');
  Serial.print(a1);  Serial.print(',');
  Serial.print(x2);  Serial.print(',');
  Serial.print(y2);  Serial.print(',');
  Serial.print(b2);  Serial.print(',');
  Serial.println(a2);
}
