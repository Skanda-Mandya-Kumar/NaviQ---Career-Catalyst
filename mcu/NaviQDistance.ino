// UNO Q MCU: Qwiic Distance + Vibro. No Linux/network/Bridge dependency.
// Install Arduino_Modulino and its dependencies. Uses current Modulino API.
#include <Modulino.h>
#include <Wire.h>
#include <math.h>

ModulinoDistance distanceSensor;
ModulinoVibro vibro;
bool distanceReady = false;
bool vibroReady = false;
uint32_t lastSample = 0, lastPulse = 0, lastValid = 0;
float distanceMm = NAN;

void setup() {
  pinMode(LED_BUILTIN, OUTPUT);
  Modulino.begin(Wire1); // UNO Q Qwiic connector, MCU-owned bus.
  vibroReady = vibro.begin();
  distanceReady = distanceSensor.begin();
  if (vibroReady) vibro.off();
  // No while(!Serial), no Bridge.begin(), no MPU handshake.
}

void loop() {
  const uint32_t now = millis();
  if (distanceReady && uint32_t(now - lastSample) >= 25) {
    lastSample = now;
    if (distanceSensor.available()) {
      const float reading = distanceSensor.get();
      if (isfinite(reading) && reading > 0) {
        distanceMm = reading;
        lastValid = now;
      }
    }
  }
  const bool fault = !distanceReady || !vibroReady ||
                     lastValid == 0 || uint32_t(now - lastValid) > 500;
  digitalWrite(LED_BUILTIN, fault ? ((now / 200) % 2) : LOW);
  if (!vibroReady) return;
  if (fault) {
    // Distinct short fault pulse, never interpret missing data as a clear path.
    if (uint32_t(now - lastPulse) >= 1500) {
      lastPulse = now;
      vibro.on(60);
    }
    return;
  }
  // Demo thresholds; calibrate with the sensor mounted before use.
  const uint32_t period = distanceMm < 350 ? 180 :
                          distanceMm < 700 ? 400 :
                          distanceMm < 1000 ? 800 : 0;
  if (period && uint32_t(now - lastPulse) >= period) {
    lastPulse = now;
    vibro.on(100); // Nonblocking timed pulse in Modulino firmware.
  }
  // Small scheduling yield; no long blocking delay.
  delay(1);
}
