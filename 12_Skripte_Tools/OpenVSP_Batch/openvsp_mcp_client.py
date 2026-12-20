#!/usr/bin/env python
"""openvsp_mcp_client.py — OpenVSP-MCP-Server ueber stdio ansprechen.

Warum dieses Skript existiert
------------------------------
Der openvsp-MCP-Server ist in Hermes als `openvsp` registriert und laeuft
unter Windows nachweislich (OpenVSP 3.57.1 / VSPAERO 7.2.2). Die Tools lassen
sich aber nur dann mit numerischen Parametern aufrufen, wenn die Zahlen
verstaendlicherweise als Strings ankommen. Grund:

* Das Modell-Backend liefert Zahlen in Tool-Argumenten als Strings.
* Hermes repariert das in `tools/arg_coercion.py` (`coerce_tool_args`) nur auf
  Top-Level-Ebene der Argumente. In verschachtelten Objekten (z. B.
  `analysis.sref` oder `analysis.alpha`) bleiben sie Strings und die
  JSON-Schema-Pruefung lehnt sie ab ("'3' is not of type 'number'").
* Der MCP-Server selbst ist nicht betroffen: er akzeptiert echte Zahlen.

Dieses Skript spricht denselben MCP-Server ueber stdio an, uebergibt die
Argumente aber unveraendert (echte Zahlen). Damit sind alle 18 Tools mit
beliebigen numerischen Parametern erreichbar.

Beispiel
--------
    C:\\OpenVSP\\mcp-venv\\Scripts\\python.exe openvsp_mcp_client.py call \
        openvsp.run_vspaero --json '{"request": {"geometry_file": "C:/pfad/ma.vsp3",
        "analysis": {"sref": 12.0, "bref": 10.0, "cref": 1.2444444444,
        "mach": 0.1, "alpha": 3.0}}}'

Alternativ Argument-Datei:
    openvsp_mcp_client.py call openvsp.run_vspaero --args-file request.json
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from pathlib import Path

# Feste Pfade dieses Rechners. Anpassen, wenn OpenVSP woanders liegt.
VENV_DIR = Path(r"C:\OpenVSP\mcp-venv")
OPENVSP_DIR = Path(r"C:\OpenVSP\OpenVSP-3.57.1-win64")
SERVER_PYTHON = VENV_DIR / "Scripts" / "python.exe"
OPENVSP_BIN = OPENVSP_DIR / "vspscript.exe"
VSPAERO_BIN = OPENVSP_DIR / "vspaero.exe"


def build_env() -> dict[str, str]:
    """Subprozess-Environment: minimiert, ohne Hermes-PYTHONPATH."""
    return {
        "PATH": os.environ.get("PATH", ""),
        "SYSTEMROOT": os.environ.get("SYSTEMROOT", r"C:\Windows"),
        "TEMP": os.environ.get("TEMP", r"C:\Windows\Temp"),
        "TMP": os.environ.get("TMP", r"C:\Windows\Temp"),
        "PYTHONPATH": "",  # entscheidend: Hermes-venv nicht erben
        "OPENVSP_BIN": str(OPENVSP_BIN),
        "VSPAERO_BIN": str(VSPAERO_BIN),
    }


def preflight() -> None:
    """Fehlende Voraussetzungen klar benennen statt mit Traceback abzubrechen."""
    missing = [p for p in (SERVER_PYTHON, OPENVSP_BIN, VSPAERO_BIN) if not p.exists()]
    if missing:
        for path in missing:
            print(f"FEHLT: {path}", file=sys.stderr)
        raise SystemExit(2)


async def _session(tool: str, arguments: dict):
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    params = StdioServerParameters(
        command=str(SERVER_PYTHON),
        args=["-m", "openvsp_mcp"],
        env=build_env(),
    )
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            if tool == "__list__":
                listed = await session.list_tools()
                return [
                    {"name": t.name, "description": (t.description or "").split("\n")[0]}
                    for t in listed.tools
                ]
            return await session.call_tool(tool, arguments)


def render(result) -> str:
    """Tool-Ergebnis als Text oder JSON ausgeben."""
    parts = []
    for item in getattr(result, "content", []) or []:
        text = getattr(item, "text", None)
        if text:
            parts.append(text)
    out = "\n".join(parts) if parts else json.dumps(result.model_dump(), indent=2, default=str)
    try:
        return json.dumps(json.loads(out), indent=2, ensure_ascii=False)
    except (ValueError, TypeError):
        return out


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("list", help="Alle Tools mit Kurzbeschreibung auflisten")

    call = sub.add_parser("call", help="Ein Tool aufrufen")
    call.add_argument("tool", help="Toolname, z. B. openvsp.run_vspaero")
    group = call.add_mutually_exclusive_group(required=True)
    group.add_argument("--json", dest="inline_json", help="Argumente als JSON-String")
    group.add_argument("--args-file", help="Pfad zu einer JSON-Datei mit den Argumenten")

    args = parser.parse_args()
    preflight()

    if args.cmd == "list":
        print(json.dumps(asyncio.run(_session("__list__", {})), indent=2, ensure_ascii=False))
        return 0

    if args.args_file:
        payload = Path(args.args_file).read_text(encoding="utf-8")
    else:
        payload = args.inline_json
    try:
        arguments = json.loads(payload)
    except ValueError as exc:
        print(f"JSON ungueltig: {exc}", file=sys.stderr)
        return 2
    if not isinstance(arguments, dict):
        print("Argumente muessen ein JSON-Objekt sein.", file=sys.stderr)
        return 2

    result = asyncio.run(_session(args.tool, arguments))
    if getattr(result, "isError", False):
        print(render(result), file=sys.stderr)
        return 1
    print(render(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
