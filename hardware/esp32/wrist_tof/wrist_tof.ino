// Wrist distance sensor for the assistive arm: VL53L5CX (8 x 8 zones) on the ESP32, one text line per frame over USB.
//
//   TOF <ms> <d0> ... <d63>   distances in mm, -1 = no valid reading in that zone
//   NEAR <mm>                 something closer than NEAR_MM (printed at most 5 times a second)
//   STOP                      the stop button was pressed (if STOP_PIN is set)
//
// Laptop side: python -m retarget.tof watch --port COM5   (product/teach/retarget/tof.py)
//
// Library: Arduino IDE > Library Manager > "SparkFun VL53L5CX Arduino Library" (works with the Pololu board too).
// Board: your Freenove ESP32-WROVER. Its camera uses GPIO 21/22, so I2C goes on GPIO 13 (SDA) and 14 (SCL),
// the same pins as the Freenove LCD lessons.
//
// Wiring (Pololu 3417 carrier):  VIN -> 3V3   GND -> GND   SDA -> GPIO13   SCL -> GPIO14   LPn: leave open
// Cable to the wrist: about 70 cm. Twist SDA with GND and SCL with GND (or use a 4-wire shielded cable).
// If it fails to start over the long cable, lower I2C_HZ to 100000. Start-up takes a few seconds (the sensor gets
// its firmware over I2C every time it powers up).

#include <Wire.h>
#include <SparkFun_VL53L5CX_Library.h>

#define SDA_PIN 13
#define SCL_PIN 14
#define I2C_HZ 400000      // 100000 for long or noisy cables
#define RATE_HZ 15         // 8 x 8 mode: 15 Hz is the sensor's maximum
#define NEAR_MM 50         // closer than this -> NEAR line (the laptop decides what to do)
#define STOP_PIN -1        // GPIO of a stop button to GND (e.g. 15), -1 = none

SparkFun_VL53L5CX tof;
VL53L5CX_ResultsData data;
unsigned long lastNear = 0;

void setup() {
  Serial.begin(115200);
  delay(200);
  if (STOP_PIN >= 0) pinMode(STOP_PIN, INPUT_PULLUP);
  Wire.begin(SDA_PIN, SCL_PIN);
  Wire.setClock(I2C_HZ);
  tof.setWireMaxPacketSize(128);  // ESP32 I2C buffer; remove this line if your library version does not have it
  Serial.println("# starting VL53L5CX (firmware upload, a few seconds)");
  if (!tof.begin()) {
    Serial.println("# VL53L5CX not found: check wiring, 3V3, SDA/SCL pins");
    while (true) delay(1000);
  }
  tof.setResolution(8 * 8);
  tof.setRangingFrequency(RATE_HZ);
  tof.startRanging();
  Serial.println("# ready");
}

void loop() {
  if (STOP_PIN >= 0 && digitalRead(STOP_PIN) == LOW) {
    Serial.println("STOP");
    delay(50);
  }
  if (!tof.isDataReady() || !tof.getRangingData(&data)) {
    delay(2);
    return;
  }
  int nearest = 100000;
  Serial.print("TOF ");
  Serial.print(millis());
  for (int i = 0; i < 64; i++) {
    uint8_t st = data.target_status[i];
    bool ok = (st == 5 || st == 9);  // 5 = valid, 9 = valid with a large pulse
    int d = ok ? data.distance_mm[i] : -1;
    if (ok && d < nearest) nearest = d;
    Serial.print(' ');
    Serial.print(d);
  }
  Serial.println();
  if (nearest < NEAR_MM && millis() - lastNear > 200) {
    Serial.print("NEAR ");
    Serial.println(nearest);
    lastNear = millis();
  }
}
