// Robotonic arm v6 safety box: stop chain read-back, servo power relays, heartbeat watchdog, AS5600 joint encoders,
// clamp switch, rail voltages, wrist distance sensor, persistent event log.
//
// Laptop/Jetson side: product/arm (python -m robotonic_arm box-check / startup --box COMx). Protocol in
// product/arm/robotonic_arm/box.py. UNTESTED ON HARDWARE (written 24 Dec 2026, before the box exists).
//
// PINNED VERSIONS (requirement SR-14, IEC 62304 SOUP list): Arduino IDE 2.3.x, board package "esp32 by Espressif
// Systems" 3.0.7, "SparkFun VL53L5CX Arduino Library" 1.0.3. Board: ESP32 Dev Module (ESP32-WROOM-32).
// Change a version only with a note in docs/compliance and a re-run of box-check.
//
// The relays, not this sketch, are the safety function: the stop chain (e-stop contact 1 + hand stop) feeds the relay
// coils through the 0.5 s off-delay timer, so a pressed stop cuts servo power even if this ESP32 hangs. This sketch
// adds: a power-on self-test of both relays with read-back, refusing to switch on while the chain is open, the
// clamp is open or a relay contact is welded, and dropping the relays when the laptop's heartbeat stops (200 ms).
//
// Wiring (see arm-full-cad wiring diagram; pins changed from v4: the servo bus is on a USB adapter for now, so
// GPIO25/26 stay free):
//   RELAY_A_PIN 27, RELAY_B_PIN 4   -> opto inputs of the two servo relays (in series in the 24 V servo feed)
//   FB_PIN 18                       <- the relays' force-guided NC mirror contacts IN SERIES to GND: LOW = both relays off
//   ESTOP_PIN 34                    <- e-stop contact 2 (NC), 10k pull-up to 3V3: HIGH = chain open = STOP
//   CLAMP_PIN -1                    <- clamp switch to GND when clamped (INPUT_PULLUP); -1 = not fitted
//   AS5600 OUT (analog mode):  shoulder -> GPIO32, elbow -> GPIO33 (ADC1, 3V3 supply on the AS5600)
//   Rail dividers (100k/10k, 24 V -> 2.2 V): 24 V -> GPIO36, 12 V -> GPIO39, 7.4 V -> GPIO35; -1 = not wired
//   VL53L5CX: SDA GPIO13, SCL GPIO14 (as in wrist_tof)

#include <Preferences.h>
#include <Wire.h>
#include <SparkFun_VL53L5CX_Library.h>

#define VERSION "1"
#define RELAY_A_PIN 27
#define RELAY_B_PIN 4
#define FB_PIN 18
#define ESTOP_PIN 34
#define CLAMP_PIN -1
#define ENC_SHOULDER_PIN 32
#define ENC_ELBOW_PIN 33
#define RAIL24_PIN 36
#define RAIL12_PIN 39
#define RAIL7_PIN 35
#define RAIL_SCALE 11.0      // (100k + 10k) / 10k
#define USE_TOF 1            // 0 when the wrist sensor is not fitted (bench)
#define SDA_PIN 13
#define SCL_PIN 14
#define WATCHDOG_MS 200
#define OFF_DELAY_MS 500     // same as the hardware timer: the laptop gets 0.5 s to hold the arm, then power goes
#define ENC_HZ 50

SparkFun_VL53L5CX tof;
VL53L5CX_ResultsData tofData;
bool tofOk = false;
Preferences prefs;

bool armed = false;          // relays wanted on
unsigned long lastHb = 0, stopSince = 0, lastEnc = 0, lastSlow = 0;
bool lastEstop = false;
uint32_t bootCount = 0;
String line;

// ------------------------------------------------------------------ persistent event log (last 32 events, NVS)
void logEvent(const char *code) {
  uint32_t seq = prefs.getUInt("seq", 0) + 1;
  char key[8], val[48];
  snprintf(key, sizeof key, "e%u", (unsigned)(seq % 32));
  snprintf(val, sizeof val, "%u %u %lu %s", (unsigned)seq, (unsigned)bootCount, millis(), code);
  prefs.putString(key, val);
  prefs.putUInt("seq", seq);
  Serial.print("EVENT ");
  Serial.println(val);
}

void dumpEvents() {
  uint32_t seq = prefs.getUInt("seq", 0);
  for (uint32_t s = (seq > 31 ? seq - 31 : 1); s <= seq; s++) {
    char key[8];
    snprintf(key, sizeof key, "e%u", (unsigned)(s % 32));
    Serial.print("EVENT ");
    Serial.println(prefs.getString(key, "?"));
  }
  Serial.println("EVENTS END");
}

// ------------------------------------------------------------------ inputs
bool estopOpen() { return digitalRead(ESTOP_PIN) == HIGH; }
bool clampOk() { return CLAMP_PIN < 0 || digitalRead(CLAMP_PIN) == LOW; }
bool relaysOffFb() { return digitalRead(FB_PIN) == LOW; }   // both mirror contacts closed = both relays off

void relays(bool a, bool b) {
  digitalWrite(RELAY_A_PIN, a ? HIGH : LOW);
  digitalWrite(RELAY_B_PIN, b ? HIGH : LOW);
}

float rail(int pin) { return pin < 0 ? 0.0 : analogReadMilliVolts(pin) / 1000.0 * RAIL_SCALE; }

float encDeg(int pin) {
  // AS5600 analog output: 0..100 % of 3V3 over one turn. No magnet gives a value too, so the laptop checks noise
  // and agreement with the servo; the I2C version (magnet detect) is a later upgrade.
  uint32_t mv = 0;
  for (int i = 0; i < 4; i++) mv += analogReadMilliVolts(pin);
  mv /= 4;
  if (mv < 20 || mv > 3280) return NAN;   // shorted / open wire
  return mv * 360.0 / 3300.0;
}

// ------------------------------------------------------------------ self-test: each relay alone must open the read-back
// Safe: the relays are in series, so one alone switches no servo power.
const char *selfTest() {
  relays(false, false);
  delay(40);
  if (estopOpen()) return "stop chain open";
  if (!clampOk()) return "clamp open";
  if (!relaysOffFb()) return "read-back says a relay is on while both are off (welded contact or wiring)";
  relays(true, false);
  delay(40);
  bool aOk = !relaysOffFb();
  relays(false, false);
  delay(40);
  if (!aOk) return "relay A did not switch (read-back unchanged)";
  if (!relaysOffFb()) return "relay A did not drop";
  relays(false, true);
  delay(40);
  bool bOk = !relaysOffFb();
  relays(false, false);
  delay(40);
  if (!bOk) return "relay B did not switch (read-back unchanged)";
  if (!relaysOffFb()) return "relay B did not drop";
  return nullptr;
}

void doArm() {
  const char *fail = selfTest();
  if (fail) {
    armed = false;
    Serial.print("SELFTEST FAIL ");
    Serial.println(fail);
    logEvent("selftest_fail");
    return;
  }
  Serial.println("SELFTEST PASS");
  armed = true;
  lastHb = millis();
  relays(true, true);
  logEvent("armed");
}

void doOff(const char *why) {
  if (armed) logEvent(why);
  armed = false;
  relays(false, false);
}

void setup() {
  Serial.begin(460800);   // ENC at 50 Hz + TOF at 15 Hz is too much for 115200
  pinMode(RELAY_A_PIN, OUTPUT);
  pinMode(RELAY_B_PIN, OUTPUT);
  relays(false, false);
  pinMode(FB_PIN, INPUT_PULLUP);
  pinMode(ESTOP_PIN, INPUT);              // GPIO34 has no internal pull-up: fit the 10k
  if (CLAMP_PIN >= 0) pinMode(CLAMP_PIN, INPUT_PULLUP);
  analogReadResolution(12);
  prefs.begin("armsafety", false);
  bootCount = prefs.getUInt("boots", 0) + 1;
  prefs.putUInt("boots", bootCount);
  delay(200);
  Serial.print("HELLO arm_safety ");
  Serial.println(VERSION);
  logEvent("boot");
  const char *fail = selfTest();          // power-on self-test; ARM repeats it every time
  Serial.print("SELFTEST ");
  if (fail) { Serial.print("FAIL "); Serial.println(fail); }
  else Serial.println("PASS");
#if USE_TOF
  Wire.begin(SDA_PIN, SCL_PIN);
  Wire.setClock(400000);
  tof.setWireMaxPacketSize(128);
  tofOk = tof.begin();
  if (tofOk) {
    tof.setResolution(8 * 8);
    tof.setRangingFrequency(15);
    tof.startRanging();
  } else {
    Serial.println("# VL53L5CX not found");
  }
#endif
}

void handle(String cmd) {
  cmd.trim();
  if (cmd == "HB") lastHb = millis();
  else if (cmd == "ARM") doArm();
  else if (cmd == "OFF") doOff("off_cmd");
  else if (cmd == "EVENTS") dumpEvents();
  else if (cmd == "HELLO") { Serial.print("HELLO arm_safety "); Serial.println(VERSION); }
}

void loop() {
  while (Serial.available()) {
    char c = Serial.read();
    if (c == '\n') { handle(line); line = ""; }
    else if (line.length() < 32) line += c;
  }
  unsigned long now = millis();
  bool es = estopOpen();
  if (es != lastEstop) {
    Serial.print("ESTOP ");
    Serial.println(es ? 1 : 0);
    if (es) { Serial.println("STOP"); logEvent("estop"); stopSince = now; }
    lastEstop = es;
  }
  if (armed && es && now - stopSince >= OFF_DELAY_MS) doOff("estop_power_off");
  if (armed && !clampOk()) doOff("clamp_open");
  if (armed && now - lastHb > WATCHDOG_MS) doOff("watchdog");
  // read-back while on: if the relays should be on, the mirror chain must be open
  if (armed && relaysOffFb()) doOff("readback_mismatch");

  if (now - lastEnc >= 1000 / ENC_HZ) {
    lastEnc = now;
    Serial.print("ENC ");
    Serial.print(now);
    Serial.print(" shoulder=");
    Serial.print(encDeg(ENC_SHOULDER_PIN), 2);
    Serial.print(" elbow=");
    Serial.println(encDeg(ENC_ELBOW_PIN), 2);
  }
  if (now - lastSlow >= 200) {
    lastSlow = now;
    Serial.print("ESTOP "); Serial.println(es ? 1 : 0);
    Serial.print("RELAY "); Serial.println(armed ? 1 : 0);
    Serial.print("FB "); Serial.println(relaysOffFb() ? 0 : 1);   // 1 = read-back says power is switched on
    if (CLAMP_PIN >= 0) { Serial.print("CLAMP "); Serial.println(clampOk() ? 1 : 0); }
    Serial.print("RAIL ");
    Serial.print(rail(RAIL24_PIN), 1); Serial.print(' ');
    Serial.print(rail(RAIL12_PIN), 1); Serial.print(' ');
    Serial.println(rail(RAIL7_PIN), 1);
  }
#if USE_TOF
  if (tofOk && tof.isDataReady() && tof.getRangingData(&tofData)) {
    Serial.print("TOF ");
    Serial.print(now);
    for (int i = 0; i < 64; i++) {
      Serial.print(' ');
      Serial.print(tofData.target_status[i] == 5 ? tofData.distance_mm[i] : -1);
    }
    Serial.println();
  }
#endif
}
