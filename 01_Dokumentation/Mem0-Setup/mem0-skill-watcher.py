"""
mem0-skill-watcher.py - Auto-Logger fuer Skill-Erstellungen
=============================================================

Ueberwacht Hermes-Skill-Ordner und loggt jede Skill-Erstellung in Mem0.

Verwendung:
    python mem0-skill-watcher.py
    
    # In eigenem Terminal/Hintergrund laufen lassen
    # Stoppe mit Ctrl+C
"""

import os
import sys
import time
import json
import logging
from pathlib import Path
from datetime import datetime, timedelta

# Setup
SKILLS_DIR = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "hermes" / "profiles" / "testbot" / "skills"
LOGGED_FILE = Path(os.environ.get("TEMP", str(Path.home()))) / "mem0-skill-watcher-logged.json"
CHECK_INTERVAL = 10  # Sekunden

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s"
)
logger = logging.getLogger("skill-watcher")

sys.path.insert(0, str(Path(__file__).resolve().parent))


def load_logged_skills() -> dict:
    """Laedt Liste der bereits geloggten Skills."""
    if LOGGED_FILE.exists():
        try:
            with open(LOGGED_FILE) as f:
                return json.load(f)
        except Exception:
            return {}
    return {}


def save_logged_skills(logged: dict):
    """Speichert Liste der geloggten Skills."""
    with open(LOGGED_FILE, "w") as f:
        json.dump(logged, f, indent=2)


def parse_skill_metadata(skill_path: Path) -> dict:
    """Parst Frontmatter einer SKILL.md (vereinfacht)."""
    skill_file = skill_path / "SKILL.md"
    if not skill_file.exists():
        return {}

    try:
        content = skill_file.read_text(encoding="utf-8", errors="replace")
    except Exception:
        return {}

    # Sehr vereinfachtes Frontmatter-Parsing
    metadata = {
        "name": skill_path.name,
        "description": "",
        "category": skill_path.parent.name
    }

    # Suche nach erstem ```...``` Block oder description im Text
    lines = content.split("\n")
    for i, line in enumerate(lines):
        if line.strip().startswith("# "):
            metadata["description"] = line.strip("# ").strip()
            break

    # Fallback: erste nicht-leere Zeile
    if not metadata["description"]:
        for line in lines:
            if line.strip() and not line.strip().startswith("#"):
                metadata["description"] = line.strip()[:200]
                break

    return metadata


def check_new_skills(logged: dict) -> list:
    """Prueft ob neue Skills im Skill-Ordner sind."""
    if not SKILLS_DIR.exists():
        return []

    new_skills = []
    for skill_dir in SKILLS_DIR.iterdir():
        if not skill_dir.is_dir():
            continue

        skill_name = skill_dir.name
        skill_file = skill_dir / "SKILL.md"

        if not skill_file.exists():
            continue

        # Mod-Zeit
        mtime = skill_file.stat().st_mtime
        last_logged = logged.get(skill_name, {}).get("mtime", 0)

        if mtime > last_logged:
            metadata = parse_skill_metadata(skill_dir)
            new_skills.append({
                "name": skill_name,
                "mtime": mtime,
                "metadata": metadata
            })

    return new_skills


def main():
    logger.info(f"Skill-Watcher gestartet - ueberwache: {SKILLS_DIR}")
    logger.info(f"Check-Intervall: {CHECK_INTERVAL}s")
    logger.info("Ctrl+C zum Beenden")

    logged = load_logged_skills()
    logger.info(f"Bereits geloggt: {len(logged)} Skills")

    try:
        # Lazy import von mem0_helper
        from mem0_helper import log_skill, check_server

        while True:
            try:
                new_skills = check_new_skills(logged)

                if new_skills:
                    if not check_server():
                        logger.warning("llama-server nicht erreichbar, ueberspringe")
                    else:
                        for skill in new_skills:
                            meta = skill["metadata"]
                            logger.info(f"Neuer Skill gefunden: {meta['name']}")
                            result = log_skill(
                                skill_name=meta["name"],
                                trigger=meta.get("description", "")[:200],
                                behavior=f"Category: {meta.get('category', 'unknown')}",
                                category=meta.get("category", ""),
                                user_id=os.environ.get("MEM0_USER_ID", "willow")
                            )
                            if result:
                                logged[meta["name"]] = {
                                    "mtime": skill["mtime"],
                                    "logged_at": datetime.now().isoformat()
                                }
                                save_logged_skills(logged)
                                logger.info(f"  -> geloggt in Mem0")
                            else:
                                logger.warning(f"  -> log_skill fehlgeschlagen")

            except Exception as e:
                logger.error(f"Fehler in Loop: {e}")

            time.sleep(CHECK_INTERVAL)

    except KeyboardInterrupt:
        logger.info("Skill-Watcher beendet (Ctrl+C)")


if __name__ == "__main__":
    main()
