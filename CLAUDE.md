# Home Assistant Project – Piet

## Setup

- **Home Assistant** draait op Mac Mini op `192.168.64.3:8123` (primair, toekomst)
- **Home Assistant** (oude instantie) op Raspberry Pi 4 (2GB) op `192.168.1.231:8123`
- **Extern bereikbaar** via `ha.vanwolleghem.com:8123`
- **MCP verbinding** via ha-mcp (lokaal op Mac, uvx stdio)
- **Project folder** `/Users/Piet/Documents/Claude/Home Assistant`

## Hardware

- **Microcontrollers** D1 Mini (ESP8266) via ESPHome
- **Lights** Philips Hue (aanwezig maar buiten scope voor nu)

## Actieve Projecten

### 1. Automatic Watering System
- **Hardware** D1 Mini + bodemvochtsensor + waterpomp
- **Status** In ontwikkeling
- **Doel** Automatisch bewateren op basis van vochtmeting

### 2. Curtain Opener (later)
- **Hardware** D1 Mini + servomotor + 3D-geprinte gordijnrail
- **Status** Gepland

## Conventies

- Gebruik **ESPHome** voor D1 Mini firmware
- Automations in **losse YAML bestanden** per project (niet alles in configuration.yaml)
- Benamingsconventie entiteiten: `[type]_[locatie]_[naam]` (bijv. `sensor_tuin_vochtigheid`)
- Gebruik **helpers** (input_number, input_boolean) voor instelbare drempelwaarden
- Voeg altijd **commentaar** toe in YAML voor onderhoud

## Werkwijze met Claude Code

- Claude heeft toegang tot HA via ha-mcp tools
- Controleer altijd bestaande entiteiten via `ha_search_entities` voor je nieuwe aanmaakt
- Maak een **backup** voor grote wijzigingen
- Test automations eerst in **trace modus** voor je ze activeert

## ESPHome conventies

- Device namen: `[project]-[locatie]` (bijv. `watering-tuin`)
- Gebruik `substitutions` voor herbruikbare waarden
- Logger altijd op `DEBUG` tijdens ontwikkeling
- OTA updates ingeschakeld

## Projectstructuur

```
/config
  /esphome
    watering-tuin.yaml
    curtain-living.yaml
  /automations
    /watering
      watering_main.yaml
    /curtain
      curtain_main.yaml
  /scripts
    watering_manual.yaml
  /dashboards
    watering.yaml
```
