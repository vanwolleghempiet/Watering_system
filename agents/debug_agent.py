#!/usr/bin/env python3
"""
Debug Agent — analyseert ESPHome logs en detecteert/lost problemen op.
Gebruik: python debug_agent.py [device_name] [--lines 200]
         python debug_agent.py watering-tuin --lines 500
"""

import anthropic
import subprocess
import json
import sys
import os
import argparse
import signal
import threading

# ── Kleuren ────────────────────────────────────────────────────────────────
MAGENTA = "\033[95m"
YELLOW  = "\033[93m"
RESET   = "\033[0m"
BOLD    = "\033[1m"
DIM     = "\033[2m"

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
        "name": "get_esphome_logs",
        "description": (
            "Haalt live logs op van een ESPHome device (via OTA/netwerk of serieel). "
            "Stopt automatisch na N seconden of N regels."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "yaml_file": {"type": "string", "description": "bijv. watering-tuin.yaml"},
                "max_lines": {"type": "integer", "description": "Max aantal logregels (standaard 150)", "default": 150},
                "timeout_secs": {"type": "integer", "description": "Max seconden wachten (standaard 15)", "default": 15},
            },
            "required": ["yaml_file"],
        },
    },
    {
        "name": "read_yaml",
        "description": "Leest de inhoud van een ESPHome YAML configuratiebestand.",
        "input_schema": {
            "type": "object",
            "properties": {
                "yaml_file": {"type": "string", "description": "bijv. watering-tuin.yaml"},
            },
            "required": ["yaml_file"],
        },
    },
    {
        "name": "validate_config",
        "description": "Valideert de ESPHome YAML syntax zonder te compileren.",
        "input_schema": {
            "type": "object",
            "properties": {
                "yaml_file": {"type": "string", "description": "bijv. watering-tuin.yaml"},
            },
            "required": ["yaml_file"],
        },
    },
    {
        "name": "run_esphome_compile",
        "description": "Compileert de ESPHome YAML en geeft compileerfouten terug.",
        "input_schema": {
            "type": "object",
            "properties": {
                "yaml_file": {"type": "string", "description": "bijv. watering-tuin.yaml"},
            },
            "required": ["yaml_file"],
        },
    },
    {
        "name": "search_esphome_docs",
        "description": (
            "Zoekt in de ESPHome documentatie naar informatie over een component of foutmelding. "
            "Geeft relevante configuratievoorbeelden en uitleg terug op basis van de ingebouwde kennis."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Zoekterm, bijv. 'ADC sensor D1 mini' of 'WiFi connection failed'"},
            },
            "required": ["query"],
        },
    },
]


def get_esphome_logs(yaml_file: str, max_lines: int = 150, timeout_secs: int = 15):
    yaml_path = os.path.join(PROJECT_DIR, yaml_file) if not os.path.isabs(yaml_file) else yaml_file
    lines = []
    timed_out = False

    try:
        proc = subprocess.Popen(
            [ESPHOME_BIN, "logs", yaml_path],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            cwd=PROJECT_DIR,
        )

        def _kill():
            nonlocal timed_out
            timed_out = True
            proc.terminate()

        timer = threading.Timer(timeout_secs, _kill)
        timer.start()

        for line in proc.stdout:
            lines.append(line.rstrip())
            if len(lines) >= max_lines:
                proc.terminate()
                break

        timer.cancel()
        proc.wait(timeout=3)

    except Exception as e:
        return {"error": str(e), "lines": lines}

    return {
        "lines": lines,
        "count": len(lines),
        "timed_out": timed_out,
        "log_text": "\n".join(lines),
    }


def read_yaml(yaml_file: str):
    yaml_path = os.path.join(PROJECT_DIR, yaml_file) if not os.path.isabs(yaml_file) else yaml_file
    try:
        with open(yaml_path) as f:
            return {"content": f.read(), "path": yaml_path}
    except FileNotFoundError:
        return {"error": f"Bestand niet gevonden: {yaml_path}"}


def validate_config(yaml_file: str):
    yaml_path = os.path.join(PROJECT_DIR, yaml_file) if not os.path.isabs(yaml_file) else yaml_file
    result = subprocess.run(
        [ESPHOME_BIN, "config", yaml_path],
        capture_output=True, text=True, cwd=PROJECT_DIR, timeout=30,
    )
    output = result.stdout + result.stderr
    return {
        "valid": result.returncode == 0,
        "output": output[-3000:] if len(output) > 3000 else output,
    }


def run_esphome_compile(yaml_file: str):
    yaml_path = os.path.join(PROJECT_DIR, yaml_file) if not os.path.isabs(yaml_file) else yaml_file
    result = subprocess.run(
        [ESPHOME_BIN, "compile", yaml_path],
        capture_output=True, text=True, cwd=PROJECT_DIR, timeout=180,
    )
    output = result.stdout + result.stderr
    # Bewaar alleen de relevante foutregels
    error_lines = [l for l in output.splitlines() if any(k in l.lower() for k in ["error", "warning", "failed", "undefined"])]
    return {
        "success": result.returncode == 0,
        "errors": error_lines[:50],
        "full_output_tail": output[-2000:] if len(output) > 2000 else output,
    }


def search_esphome_docs(query: str):
    # Dit is een 'nep' tool — de kennisbase van Claude bevat ESPHome docs.
    # We retourneren een instructie zodat Claude zijn ingebouwde kennis gebruikt.
    return {
        "instruction": f"Gebruik je ingebouwde kennis over ESPHome om '{query}' te beantwoorden. "
                       "Geef concrete YAML-voorbeelden en uitleg."
    }


def execute_tool(name: str, inputs: dict):
    try:
        if name == "get_esphome_logs":
            return get_esphome_logs(**inputs)
        elif name == "read_yaml":
            return read_yaml(**inputs)
        elif name == "validate_config":
            return validate_config(**inputs)
        elif name == "run_esphome_compile":
            return run_esphome_compile(**inputs)
        elif name == "search_esphome_docs":
            return search_esphome_docs(**inputs)
        return {"error": f"Onbekende tool: {name}"}
    except Exception as e:
        return {"error": str(e)}


# ── Agent loop ─────────────────────────────────────────────────────────────

def run_debug_agent(device: str, problem: "str | None" = None, lines: int = 150):
    yaml_file = f"{device}.yaml" if not device.endswith(".yaml") else device
    device_name = device.replace(".yaml", "")

    if problem:
        prompt = f"Debug '{device_name}': {problem}"
    else:
        prompt = (
            f"Analyseer '{device_name}' volledig:\n"
            "1. Valideer de YAML config\n"
            f"2. Haal logs op ({lines} regels)\n"
            "3. Detecteer fouten, waarschuwingen of verdacht gedrag\n"
            "4. Geef concrete oplossingen met YAML-voorbeelden"
        )

    print(c(f"\n🔍 Debug Agent gestart voor: {device_name}\n", BOLD, MAGENTA))

    system = (
        "Je bent een ESPHome debug-expert. "
        "Analyseer logs en configuraties grondig. "
        "Geef concrete, toepasbare oplossingen in het Nederlands. "
        "Gebruik YAML code blocks voor configuratievoorbeelden."
    )

    messages = [{"role": "user", "content": prompt}]

    while True:
        response = client.messages.create(
            model="claude-opus-4-6",
            max_tokens=8192,
            thinking={"type": "adaptive"},
            system=system,
            tools=tools,
            messages=messages,
        )

        for block in response.content:
            if block.type == "thinking" and block.thinking.strip():
                thinking = block.thinking[:500] + "..." if len(block.thinking) > 500 else block.thinking
                print(c(f"\n[💭 Redenering]\n{thinking}\n", DIM, YELLOW))
            elif block.type == "text" and block.text.strip():
                print(c(block.text, MAGENTA))

        if response.stop_reason == "end_turn":
            break

        if response.stop_reason == "tool_use":
            messages.append({"role": "assistant", "content": response.content})
            tool_results = []

            for block in response.content:
                if block.type == "tool_use":
                    print(c(f"  🛠  {block.name}({json.dumps(block.input, ensure_ascii=False)})", YELLOW, DIM))
                    result = execute_tool(block.name, block.input)
                    tool_results.append({
                        "type": "tool_result",
                        "tool_use_id": block.id,
                        "content": json.dumps(result, ensure_ascii=False),
                    })

            messages.append({"role": "user", "content": tool_results})
        else:
            break

    print(c("\n✅ Debug Agent klaar.\n", BOLD, MAGENTA))


# ── Main ───────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Debug ESPHome device")
    parser.add_argument("device", nargs="?", default="watering-tuin",
                        help="Device naam of YAML bestand (bijv. watering-tuin)")
    parser.add_argument("--problem", "-p", help="Specifiek probleem om te debuggen")
    parser.add_argument("--lines", "-l", type=int, default=150, help="Aantal logregels (standaard 150)")
    args = parser.parse_args()

    run_debug_agent(args.device, args.problem, args.lines)
