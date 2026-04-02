#pragma once
#include "esphome.h"

// Adafruit STEMMA Soil Sensor (seesaw chip, I2C 0x36)
// Leest: bodemtemperatuur (°C) en capacitieve vochtigheid (ruwe waarde 200–2000)

#define SEESAW_ADDR 0x36

// Seesaw protocol registers
#define STATUS_BASE    0x00
#define STATUS_TEMP    0x04
#define TOUCH_BASE     0x0F
#define TOUCH_CHANNEL  0x10

class SeesawSoilSensor : public PollingComponent {
 public:
  sensor::Sensor *temperature = new sensor::Sensor();
  sensor::Sensor *moisture    = new sensor::Sensor();

  // Update elke 30 seconden
  SeesawSoilSensor() : PollingComponent(30000) {}

  void update() override {
    read_temperature_();
    read_moisture_();
  }

 private:
  void read_temperature_() {
    // Stuur read-opdracht
    Wire.beginTransmission(SEESAW_ADDR);
    Wire.write(STATUS_BASE);
    Wire.write(STATUS_TEMP);
    if (Wire.endTransmission() != 0) {
      ESP_LOGW("seesaw", "I2C fout bij temperatuur schrijven");
      return;
    }
    delayMicroseconds(1000);

    // Lees 4 bytes terug
    Wire.requestFrom((uint8_t)SEESAW_ADDR, (uint8_t)4);
    if (Wire.available() < 4) {
      ESP_LOGW("seesaw", "Onvoldoende bytes voor temperatuur (%d)", Wire.available());
      return;
    }
    int32_t raw = ((uint32_t)Wire.read() << 24) |
                  ((uint32_t)Wire.read() << 16) |
                  ((uint32_t)Wire.read() << 8)  |
                   (uint32_t)Wire.read();
    float temp = (float)raw / 65536.0f;
    ESP_LOGD("seesaw", "Temperatuur: %.1f °C", temp);
    temperature->publish_state(temp);
  }

  void read_moisture_() {
    // Stuur read-opdracht
    Wire.beginTransmission(SEESAW_ADDR);
    Wire.write(TOUCH_BASE);
    Wire.write(TOUCH_CHANNEL);
    if (Wire.endTransmission() != 0) {
      ESP_LOGW("seesaw", "I2C fout bij vochtigheid schrijven");
      return;
    }
    delay(5);  // Seesaw heeft iets meer tijd nodig voor capacitieve meting

    // Lees 2 bytes terug
    Wire.requestFrom((uint8_t)SEESAW_ADDR, (uint8_t)2);
    if (Wire.available() < 2) {
      ESP_LOGW("seesaw", "Onvoldoende bytes voor vochtigheid (%d)", Wire.available());
      return;
    }
    uint16_t raw = ((uint16_t)Wire.read() << 8) | Wire.read();
    ESP_LOGD("seesaw", "Vochtigheid (ruw): %d", raw);
    moisture->publish_state((float)raw);
  }
};
