#!/usr/bin/env python3
"""
Data Agent — leest sensor- en entity-data uit Home Assistant.
Gebruik: python data_agent.py [vraag]
Vereist: HA_TOKEN omgevingsvariabele (Long-Lived Access Token van HA)

HA URL: http://192.168.1.231:8123
"""

import anthropic
import requests
import json
import sys
import os
import argparse

# ── Kleuren ────────────────────────────────────────────────────────────────
GREEN  = "\033[92m"
CYAN   = "\033[96m"
RESET  = "\033[0m"
BOLD   = "\033[1m"
DIM    = "\033[2m"

def c(text, *codes): return "".join(codes) + str(text) + RESET
from datetime import datetime, timedelta

HA_URL = "http://192.168.1.231:8123"

# Laad .env als HA_TOKEN niet al in de omgeving staat
_env_file = os.path.join(os.path.dirname(__file__), ".env")
if os.path.exists(_env_file):
    with open(_env_file) as _f:
        for _line in _f:
            _line = _line.strip()
            if _line and not _line.startswith("#") and "=" in _line:
                _k, _v = _line.split("=", 1)
                os.environ.setdefault(_k.strip(), _v.strip())

HA_TOKEN = os.environ.get("HA_TOKEN", "")

client = anthropic.Anthropic()


def _ha_headers():
    if not HA_TOKEN:
        raise RuntimeError("HA_TOKEN omgevingsvariabele is niet ingesteld. "
                           "Maak een Long-Lived Access Token aan in HA (Profiel → Beveiliging).")
    return {"Authorization": f"Bearer {HA_TOKEN}", "Content-Type": "application/json"}


# ── Tools ──────────────────────────────────────────────────────────────────

tools = [
    {
        "name": "get_entity_state",
        "description": "Geeft de huidige staat (state + attributen) van één HA-entiteit.",
        "input_schema": {
            "type": "object",
            "properties": {
                "entity_id": {"type": "string", "description": "bijv. sensor.plant_moisture"}
            },
            "required": ["entity_id"],
        },
    },
    {
        "name": "search_entities",
        "description": "Zoekt HA-entiteiten op naam of domein. Geeft lijst van entity_id's terug.",
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Zoekterm, bijv. 'watering' of 'sensor'"},
                "domain": {"type": "string", "description": "Optioneel domeinfilter, bijv. 'sensor', 'switch', 'binary_sensor'"},
            },
            "required": ["query"],
        },
    },
    {
        "name": "get_history",
        "description": "Geeft de geschiedenis van een entiteit voor de afgelopen N uur.",
        "input_schema": {
            "type": "object",
            "properties": {
                "entity_id": {"type": "string"},
                "hours": {"type": "integer", "description": "Aantal uur terug (standaard 24)", "default": 24},
            },
            "required": ["entity_id"],
        },
    },
    {
        "name": "get_all_states",
        "description": "Geeft alle entity states terug, optioneel gefilterd op domein.",
        "input_schema": {
            "type": "object",
            "properties": {
                "domain": {"type": "string", "description": "Optioneel: filter op domein (bijv. 'sensor')"},
            },
            "required": [],
        },
    },
    {
        "name": "call_service",
        "description": "Roept een HA service aan (bijv. een schakelaar aan/uitzetten).",
        "input_schema": {
            "type": "object",
            "properties": {
                "domain": {"type": "string", "description": "bijv. 'switch'"},
                "service": {"type": "string", "description": "bijv. 'turn_on'"},
                "entity_id": {"type": "string", "description": "bijv. 'switch.waterpomp'"},
            },
            "required": ["domain", "service", "entity_id"],
        },
    },
]


def get_entity_state(entity_id: str):
    r = requests.get(f"{HA_URL}/api/states/{entity_id}", headers=_ha_headers(), timeout=10)
    r.raise_for_status()
    return r.json()


def search_entities(query: str, domain: "str | None" = None):
    r = requests.get(f"{HA_URL}/api/states", headers=_ha_headers(), timeout=10)
    r.raise_for_status()
    states = r.json()
    q = query.lower()
    results = []
    for s in states:
        eid = s["entity_id"]
        name = s.get("attributes", {}).get("friendly_name", "").lower()
        if domain and not eid.startswith(domain + "."):
            continue
        if q in eid.lower() or q in name:
            results.append({
                "entity_id": eid,
                "state": s["state"],
                "friendly_name": s.get("attributes", {}).get("friendly_name", ""),
            })
    return {"results": results[:30], "total": len(results)}


def get_history(entity_id: str, hours: int = 24):
    start = (datetime.utcnow() - timedelta(hours=hours)).isoformat() + "Z"
    r = requests.get(
        f"{HA_URL}/api/history/period/{start}",
        headers=_ha_headers(),
        params={"filter_entity_id": entity_id, "minimal_response": True},
        timeout=15,
    )
    r.raise_for_status()
    data = r.json()
    if not data:
        return {"history": [], "entity_id": entity_id}
    # Trim: geef max 100 datapunten terug
    entries = data[0] if data else []
    if len(entries) > 100:
        entries = entries[-100:]
    simplified = [{"state": e["state"], "last_changed": e.get("last_changed", "")} for e in entries]
    return {"entity_id": entity_id, "history": simplified, "count": len(simplified)}


def get_all_states(domain: "str | None" = None):
    r = requests.get(f"{HA_URL}/api/states", headers=_ha_headers(), timeout=10)
    r.raise_for_status()
    states = r.json()
    if domain:
        states = [s for s in states if s["entity_id"].startswith(domain + ".")]
    simplified = [
        {
            "entity_id": s["entity_id"],
            "state": s["state"],
            "friendly_name": s.get("attributes", {}).get("friendly_name", ""),
            "unit": s.get("attributes", {}).get("unit_of_measurement", ""),
        }
        for s in states
    ]
    return {"entities": simplified[:50], "total": len(simplified)}


def call_service(domain: str, service: str, entity_id: str):
    r = requests.post(
        f"{HA_URL}/api/services/{domain}/{service}",
        headers=_ha_headers(),
        json={"entity_id": entity_id},
        timeout=10,
    )
    r.raise_for_status()
    return {"success": True, "status_code": r.status_code}


def execute_tool(name: str, inputs: dict):
    try:
        if name == "get_entity_state":
            return get_entity_state(**inputs)
        elif name == "search_entities":
            return search_entities(**inputs)
        elif name == "get_history":
            return get_history(**inputs)
        elif name == "get_all_states":
            return get_all_states(**inputs)
        elif name == "call_service":
            return call_service(**inputs)
        return {"error": f"Onbekende tool: {name}"}
    except Exception as e:
        return {"error": str(e)}


# ── Agent loop ─────────────────────────────────────────────────────────────

def run_data_agent(question: str):
    print(c(f"\n📊 Data Agent gestart\n", BOLD, GREEN))

    system = (
        "Je bent een Home Assistant data-assistent voor het Watering Tuin project. "
        f"HA draait op {HA_URL}. "
        "Gebruik de tools om entiteiten op te zoeken en data op te halen. "
        "Geef duidelijke, beknopte antwoorden in het Nederlands."
    )

    messages = [{"role": "user", "content": question}]

    while True:
        response = client.messages.create(
            model="claude-opus-4-6",
            max_tokens=4096,
            system=system,
            tools=tools,
            messages=messages,
        )

        for block in response.content:
            if block.type == "text" and block.text.strip():
                print(c(block.text, GREEN))

        if response.stop_reason == "end_turn":
            break

        if response.stop_reason == "tool_use":
            messages.append({"role": "assistant", "content": response.content})
            tool_results = []

            for block in response.content:
                if block.type == "tool_use":
                    print(c(f"  🔍 {block.name}({json.dumps(block.input, ensure_ascii=False)})", CYAN, DIM))
                    result = execute_tool(block.name, block.input)
                    tool_results.append({
                        "type": "tool_result",
                        "tool_use_id": block.id,
                        "content": json.dumps(result, ensure_ascii=False),
                    })

            messages.append({"role": "user", "content": tool_results})
        else:
            break

    print(c("\n✅ Data Agent klaar.\n", BOLD, GREEN))


# ── Main ───────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Lees data uit Home Assistant")
    parser.add_argument("question", nargs="?", default="Wat is de huidige staat van alle watering-sensoren?")
    args = parser.parse_args()

    if not HA_TOKEN:
        print("⚠️  Stel HA_TOKEN in: export HA_TOKEN='jouw-token'")
        print("   Token aanmaken: HA → Profiel → Beveiliging → Long-Lived Access Token")
        sys.exit(1)

    run_data_agent(args.question)
