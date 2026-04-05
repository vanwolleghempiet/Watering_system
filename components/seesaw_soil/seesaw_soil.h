#pragma once
#include "esphome/core/component.h"
#include "esphome/core/log.h"
#include "esphome/components/sensor/sensor.h"
#include "esphome/components/i2c/i2c.h"

namespace esphome {
namespace seesaw_soil {

static const char *const TAG = "seesaw_soil";

// Seesaw I2C registers (Adafruit STEMMA Soil Sensor)
static const uint8_t SEESAW_STATUS_BASE   = 0x00;
static const uint8_t SEESAW_STATUS_TEMP   = 0x04;
static const uint8_t SEESAW_TOUCH_BASE    = 0x0F;
static const uint8_t SEESAW_TOUCH_CHANNEL = 0x10;

class SeesawSoilComponent : public PollingComponent, public i2c::I2CDevice {
 public:
  void set_temperature_sensor(sensor::Sensor *s) { temperature_ = s; }
  void set_moisture_sensor(sensor::Sensor *s)    { moisture_ = s; }

  float get_setup_priority() const override { return setup_priority::DATA; }

  void setup() override {
    ESP_LOGCONFIG(TAG, "Seesaw Soil Sensor initialiseren...");
    // Ping de sensor: vraag hardware ID op
    uint8_t cmd[2] = {SEESAW_STATUS_BASE, 0x01};
    if (this->write(cmd, 2) != i2c::ERROR_OK) {
      ESP_LOGE(TAG, "Sensor NIET gevonden op I2C adres 0x%02X", this->address_);
      this->mark_failed();
    }
  }

  void update() override {
    read_temperature_();
    delay(10);  // Laat I2C bus stabiliseren voor volgende meting
    read_moisture_();
  }

  void dump_config() override {
    ESP_LOGCONFIG(TAG, "Seesaw Soil Sensor:");
    LOG_I2C_DEVICE(this);
    LOG_SENSOR("  ", "Temperatuur", this->temperature_);
    LOG_SENSOR("  ", "Vochtigheid", this->moisture_);
  }

 protected:
  sensor::Sensor *temperature_{nullptr};
  sensor::Sensor *moisture_{nullptr};

  void read_temperature_() {
    if (this->temperature_ == nullptr) return;

    uint8_t cmd[2] = {SEESAW_STATUS_BASE, SEESAW_STATUS_TEMP};
    if (this->write(cmd, 2) != i2c::ERROR_OK) {
      ESP_LOGW(TAG, "I2C schrijffout (temperatuur)");
      return;
    }
    delayMicroseconds(1000);

    uint8_t buf[4];
    if (this->read(buf, 4) != i2c::ERROR_OK) {
      ESP_LOGW(TAG, "I2C leesfout (temperatuur)");
      return;
    }
    // Seesaw geeft een 32-bit fixed-point waarde terug (16.16 formaat)
    int32_t raw = ((uint32_t)buf[0] << 24) | ((uint32_t)buf[1] << 16) |
                  ((uint32_t)buf[2] << 8)  |  (uint32_t)buf[3];
    float temp = (float)raw / 65536.0f;
    ESP_LOGD(TAG, "Temperatuur: %.1f°C", temp);
    this->temperature_->publish_state(temp);
  }

  void read_moisture_() {
    if (this->moisture_ == nullptr) return;

    // Neem 3 metingen en gebruik de mediaan om WiFi TX-ruis te onderdrukken.
    // Het ESP8266 WiFi-radio veroorzaakt stroompieken die individuele metingen
    // kunnen verstoren; de mediaan van 3 laat uitschieters niet doorslaan.
    uint16_t readings[3];
    for (uint8_t i = 0; i < 3; i++) {
      uint8_t cmd[2] = {SEESAW_TOUCH_BASE, SEESAW_TOUCH_CHANNEL};
      if (this->write(cmd, 2) != i2c::ERROR_OK) {
        ESP_LOGW(TAG, "I2C schrijffout (vochtigheid, meting %d)", i);
        return;
      }
      delay(15);  // Seesaw capacitieve meting heeft 10–20ms nodig
      uint8_t buf[2];
      if (this->read(buf, 2) != i2c::ERROR_OK) {
        ESP_LOGW(TAG, "I2C leesfout (vochtigheid, meting %d)", i);
        return;
      }
      readings[i] = ((uint16_t)buf[0] << 8) | buf[1];
      if (i < 2) delay(10);  // Kleine pauze tussen metingen
    }

    // Mediaan van 3 (sorteer in-place)
    if (readings[0] > readings[1]) { uint16_t t = readings[0]; readings[0] = readings[1]; readings[1] = t; }
    if (readings[1] > readings[2]) { uint16_t t = readings[1]; readings[1] = readings[2]; readings[2] = t; }
    if (readings[0] > readings[1]) { uint16_t t = readings[0]; readings[0] = readings[1]; readings[1] = t; }
    uint16_t raw = readings[1];

    ESP_LOGD(TAG, "Vochtigheid (mediaan): %d  (metingen: %d, %d, %d)", raw, readings[0], readings[1], readings[2]);
    this->moisture_->publish_state((float)raw);
  }
};

}  // namespace seesaw_soil
}  // namespace esphome
