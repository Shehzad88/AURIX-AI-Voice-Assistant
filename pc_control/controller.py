"""Safe, discoverable Windows application launching."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path


class ApplicationController:
    """Launch registered names or Start-menu shortcuts without typing into Start."""

    DEFAULT_ALIASES = {
        "code": "visual studio code",
        "vscode": "visual studio code",
        "browser": "microsoft edge",
        "web browser": "microsoft edge",
        "internet browser": "microsoft edge",
    }

    def __init__(self) -> None:
        self.aliases = dict(self.DEFAULT_ALIASES)
        try:
            configured = json.loads(os.environ.get("VOICE_APP_ALIASES", "") or "{}")
            if isinstance(configured, dict):
                self.aliases.update({
                    str(alias).casefold().strip(): str(target).casefold().strip()
                    for alias, target in configured.items()
                    if str(alias).strip() and str(target).strip()
                })
        except (json.JSONDecodeError, TypeError):
            pass

    def resolve_alias(self, name: str) -> str:
        clean = str(name or "").strip().casefold()
        return self.aliases.get(clean, clean)

    def launch(self, name: str) -> bool:
        if os.name != "nt":
            return False
        target = self.resolve_alias(name)
        if not target or len(target) > 120 or any(char in target for char in '\\/:*?"<>|'):
            return False

        executable = shutil.which(target)
        if executable:
            subprocess.Popen([executable])
            return True

        roots = [
            Path(os.environ.get("APPDATA", "")) / "Microsoft" / "Windows" / "Start Menu" / "Programs",
            Path(os.environ.get("ProgramData", r"C:\ProgramData")) / "Microsoft" / "Windows" / "Start Menu" / "Programs",
        ]
        for root in roots:
            if not root.is_dir():
                continue
            for shortcut in root.rglob("*"):
                if shortcut.suffix.casefold() not in (".lnk", ".appref-ms", ".url"):
                    continue
                if shortcut.stem.casefold() == target or target in shortcut.stem.casefold():
                    os.startfile(str(shortcut))
                    return True
        return False
