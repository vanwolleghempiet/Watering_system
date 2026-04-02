#!/usr/bin/env python3
"""
Flash Agent — compileert en flasht ESPHome YAML naar D1 Mini via Mac.
Gebruik: python flash_agent.py [yaml_file] [--device /dev/cu.xxx]
"""

import anthropic
import subprocess
import json
import sys
import glob
import os
import argparse

# ── Kleuren ────────────────────────────────────────────────────────────────
BLUE   = "\033[94m"
CYAN   = "\033[96m"
RESET  = "\033[0m"
BOLD   = "\033[1m"
DIM    = "\033[2m"

def c(text, *codes): return "".join(codes) + str(text) + RESET

PROJECT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Laad .env
_env_file = os.path.join(os.path.dirname(__file__), ".env")
if os.path.exists(_env_file):
    with open(_env_file) as _f:
        for _line in _f:
            _line = _line.strip()
            if _line and not _line.startswith("#") and "=" in _line:
                _k, _v = _line.split("=", 1)
                os.environ.setdefault(_k.strip(), _v.strip())
ESPHOME_BIN = os.path.join(PROJECT_DIR, ".venv/bin/esphome")

client = anthropic.Anthropic()

# ── Tools ──────────────────────────────────────────────────────────────────

tools = [
    {
        "name": "list_serial_ports",
        "description": "Geeft een lijst van beschikbare USB serial poorten op de Mac.",
        "input_schema": {"type": "object", "properties": {}, "required": []},
    },
    {
        "name": "run_esphome",
        "description": (
            "Voert een ESPHome commando uit. "
            "Commando's: 'compile' (alleen compileren), 'run' (compileren + flashen), 'logs' (logs bekijken). "
            "device is optioneel bij run (bijv. /dev/cu.usbserial-3110)."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "command": {"type": "string", "enum": ["compile", "run", "logs"]},
                "yaml_file": {"type": "string", "description": "Pad naar de YAML file, relatief aan projectmap."},
                "device": {"type": "string", "description": "Optioneel: USB poort, bijv. /dev/cu.usbserial-3110"},
            },
            "required": ["command", "yaml_file"],
        },
    },
]


def list_serial_ports():
    ports = glob.glob("/dev/cu.usbserial-*")
    return {"ports": ports, "count": len(ports)}


def run_esphome(command: str, yaml_file: str, device: "str | None" = None):
    yaml_path = os.path.join(PROJECT_DIR, yaml_file) if not os.path.isabs(yaml_file) else yaml_file
    cmd = [ESPHOME_BIN, command, yaml_path]
    if command == "run" and device:
        cmd += ["--device", device]

    result = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        cwd=PROJECT_DIR,
        timeout=300,
    )
    output = result.stdout + result.stderr
    # Trim zodat het niet te groot wordt in de context
    if len(output) > 4000:
        output = "...(ingekort)...\n" + output[-4000:]
    return {
        "exit_code": result.returncode,
        "output": output,
        "success": result.returncode == 0,
    }


def execute_tool(name: str, inputs: dict):
    if name == "list_serial_ports":
        return list_serial_ports()
    elif name == "run_esphome":
        return run_esphome(**inputs)
    return {"error": f"Onbekende tool: {name}"}


# ── Agent loop ─────────────────────────────────────────────────────────────

def run_flash_agent(yaml_file: str, device: "str | None" = None):
    # Bepaal device_name uit yaml_file (bijv. watering-tuin.yaml → watering-tuin)
    device_name = yaml_file.replace(".yaml", "").split("/")[-1]

    if device:
        hint = f"Gebruik device '{device}'."
        strategy = "direct"
    else:
        hint = ""
        strategy = "ota_first"

    prompt = (
        f"Flash '{yaml_file}' naar de D1 Mini.\n"
        f"{hint}\n\n"
        f"Strategie: {'OTA (WiFi) eerst, USB als fallback.' if strategy == 'ota_first' else 'Gebruik opgegeven device.'}\n\n"
        "Stappen:\n"
        + (f"1. Flash direct via opgegeven device '{device}' (run_esphome command='run', device='{device}').\n"
           "2. Als dat mislukt: lijst USB serial poorten en probeer elke poort.\n"
           if strategy == "direct" else
           f"1. Probeer OTA via IP '192.168.1.102' eerst (run_esphome command='run', device='192.168.1.102').\n"
           "2. Als OTA mislukt: lijst USB serial poorten en probeer elke poort.\n")
        + "3. Rapporteer of het via OTA of USB gelukt is, en hoe lang het duurde."
    )

    print(c(f"\n🔧 Flash Agent gestart voor: {yaml_file}\n", BOLD, BLUE))

    messages = [{"role": "user", "content": prompt}]

    while True:
        response = client.messages.create(
            model="claude-opus-4-6",
            max_tokens=4096,
            tools=tools,
            messages=messages,
        )

        # Print tekst direct
        for block in response.content:
            if block.type == "text" and block.text.strip():
                print(c(block.text, BLUE))

        if response.stop_reason == "end_turn":
            break

        if response.stop_reason == "tool_use":
            messages.append({"role": "assistant", "content": response.content})
            tool_results = []

            for block in response.content:
                if block.type == "tool_use":
                    print(c(f"  ⚙  {block.name}({json.dumps(block.input, ensure_ascii=False)})", CYAN, DIM))
                    result = execute_tool(block.name, block.input)
                    if block.name == "run_esphome":
                        print(c(result.get("output", "")[-1000:], DIM))
                    tool_results.append({
                        "type": "tool_result",
                        "tool_use_id": block.id,
                        "content": json.dumps(result, ensure_ascii=False),
                    })

            messages.append({"role": "user", "content": tool_results})
        else:
            break

    print(c("\n✅ Flash Agent klaar.\n", BOLD, BLUE))


# ── Main ───────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Flash ESPHome YAML naar D1 Mini")
    parser.add_argument("yaml_file", nargs="?", default="watering-tuin.yaml")
    parser.add_argument("--device", "-d", help="USB poort (bijv. /dev/cu.usbserial-3110)")
    args = parser.parse_args()

    run_flash_agent(args.yaml_file, args.device)
