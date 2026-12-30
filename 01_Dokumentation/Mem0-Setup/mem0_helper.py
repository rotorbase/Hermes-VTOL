"""
mem0_helper.py - Integration-Layer fuer Hermes mit On-Demand GPU-Loading
========================================================================

Drei Hauptfunktionen mit Auto-Start:
- add_fact(text, user_id): Speichert Fakt - startet Server wenn noetig
- recall(query, user_id, k=5): Sucht Fakten - startet Server wenn noetig
- log_skill(skill_name, trigger, behavior, user_id): Loggt Skill

VERHALTEN:
- Server laeuft nicht? -> startet automatisch (10-20s), fuehrt Operation aus
- Server laeuft? -> nutzt direkt
- Watchdog macht Auto-Stop nach 10 Min GPU-Inaktivitaet

Verwendung:
    from mem0_helper import add_fact, recall, log_skill
    add_fact("User fliegt morgen die Drohne in Berlin.", user_id="willow")
"""

import json
import logging
import os
import subprocess
import time
from pathlib import Path
from typing import Optional

SCRIPT_DIR = Path(__file__).resolve().parent
CONFIG_PATH = SCRIPT_DIR / "mem0-config.json"
# User-ID der gespeicherten Fakten: env-var uebersteuerbar, Default unveraendert.
USER_ID = os.environ.get("MEM0_USER_ID", "willow")


def get_api_key() -> str:
    """API-Key aus Umgebungsvariable oder lokaler mem0-config.json (nie im Repo)."""
    key = os.environ.get("MEM0_LLAMA_API_KEY")
    if key:
        return key
    try:
        with open(CONFIG_PATH) as f:
            return json.load(f).get("llm", {}).get("config", {}).get("api_key", "")
    except Exception:
        return ""


_memory = None


def get_memory():
    """Lazy-Init: Memory-Instanz."""
    global _memory
    if _memory is None:
        from mem0 import Memory
        with open(CONFIG_PATH) as f:
            config = json.load(f)
        _memory = Memory.from_config(config)
        logging.info("mem0_helper: Memory-Instanz erstellt")
    return _memory


def check_server() -> bool:
    """Prueft ob llama-server laeuft."""
    import urllib.request
    try:
        req = urllib.request.Request(
            "http://127.0.0.1:50260/v1/models",
            headers={"Authorization": f"Bearer {get_api_key()}"}
        )
        with urllib.request.urlopen(req, timeout=2) as r:
            return r.status == 200
    except Exception:
        return False


def ensure_server(timeout: int = 60) -> bool:
    """
    Stellt sicher dass der Mem0-Stack laeuft.
    Startet automatisch wenn noetig.

    Returns:
        True wenn Server laeuft, False bei Timeout
    """
    if check_server():
        return True

    logging.info("mem0_helper: Server laeuft nicht, starte mem0-stack...")

    script = SCRIPT_DIR / "mem0-server.ps1"
    try:
        subprocess.Popen(
            ["powershell.exe", "-ExecutionPolicy", "Bypass", "-File", str(script), "-Action", "start"],
            creationflags=subprocess.CREATE_NO_WINDOW,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except Exception as e:
        logging.error(f"mem0_helper: Konnte Server nicht starten: {e}")
        return False

    start = time.time()
    while time.time() - start < timeout:
        if check_server():
            elapsed = int(time.time() - start)
            logging.info(f"mem0_helper: Server ready nach {elapsed}s")
            global _memory
            _memory = None
            return True
        time.sleep(2)

    logging.error(f"mem0_helper: Server nicht ready nach {timeout}s")
    return False


def add_fact(text: str, user_id: str = USER_ID) -> Optional[dict]:
    """Speichert Fakt. Startet GPU on-demand."""
    if not text or not text.strip():
        return None
    if not ensure_server():
        return None
    try:
        m = get_memory()
        result = m.add(text, user_id=user_id)
        facts = result.get("results", [])
        logging.info(f"mem0_helper.add_fact: {len(facts)} Fakt(en) gespeichert")
        return result
    except Exception as e:
        logging.error(f"mem0_helper.add_fact fehlgeschlagen: {e}")
        return None


def recall(query: str, user_id: str = USER_ID, k: int = 5) -> str:
    """Semantische Suche. Startet GPU on-demand."""
    if not query or not query.strip():
        return ""
    if not ensure_server():
        return ""
    try:
        m = get_memory()
        results = m.search(query, filters={"user_id": user_id}, k=k)
        facts = results.get("results", [])
        if not facts:
            return ""
        lines = []
        for f in facts[:k]:
            mem = f.get("memory", "")
            score = f.get("score", 0)
            if mem:
                lines.append(f"- {mem}  (Relevanz: {score:.2f})")
        return "\n".join(lines) if lines else ""
    except Exception as e:
        logging.error(f"mem0_helper.recall fehlgeschlagen: {e}")
        return ""


def log_skill(skill_name: str, trigger: str, behavior: str,
              user_id: str = USER_ID, category: str = "") -> Optional[dict]:
    """Loggt Skill-Erstellung. Startet GPU on-demand."""
    text = f"Skill erstellt: '{skill_name}' in Kategorie '{category}'. Trigger: {trigger}. Behavior: {behavior}."
    return add_fact(text, user_id=user_id)


if __name__ == "__main__":
    import sys
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")

    if len(sys.argv) < 2:
        print("Usage: python mem0_helper.py [add|recall|log_skill|status] [args]")
        sys.exit(1)

    cmd = sys.argv[1]
    if cmd == "add":
        result = add_fact(sys.argv[2])
        print(json.dumps(result, indent=2, ensure_ascii=False) if result else "None")
    elif cmd == "recall":
        result = recall(sys.argv[2], k=int(sys.argv[3]) if len(sys.argv) > 3 else 5)
        print(result or "Keine Treffer")
    elif cmd == "log_skill":
        result = log_skill(sys.argv[2], sys.argv[3], sys.argv[4])
        print(json.dumps(result, indent=2, ensure_ascii=False) if result else "None")
    elif cmd == "status":
        print(f"Server: {'laufend' if check_server() else 'gestoppt'}")
    else:
        print(f"Unbekannt: {cmd}")
        sys.exit(1)
