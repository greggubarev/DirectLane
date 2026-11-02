"""Manage process-routing rules in a separately installed routing engine."""

import json
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import uuid
import zipfile


SETTINGS_PATH = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming")) / "TrafikRuler" / "settings.json"
DATA_DIR = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local")) / "DirectLane"
BUNDLE_DIR = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
ENGINE_ZIP = BUNDLE_DIR / "engine-1.1.0.zip"
if not ENGINE_ZIP.is_file():
    ENGINE_ZIP = BUNDLE_DIR / "assets" / "engine-1.1.0.zip"
ENGINE_ZIP_SHA256 = "968565b877ea4a7cfcccea664ae7c6ebafec65e25a31af6c4abd296995dffa10"
ENGINE_FILES = {
    "LICENSE": "3972dc9744f6499f0f9b2dbf76696f2ae7ad8af9b23dde66d6af86c9dfb36986",
    "THIRD_PARTY_NOTICES.md": "d225c73258bd52c4151c7dbc74c85b43e3fa81422fae965c6bda93db1794c38e",
    "TrafikRuler.exe": "68fb2da96ef9cc5d21feac94476f34eede6243b1d213e4606074d94ab7860d9b",
    "WinDivert.dll": "c1e060ee19444a259b2162f8af0f3fe8c4428a1c6f694dce20de194ac8d7d9a2",
    "WinDivert64.sys": "8da085332782708d8767bcace5327a6ec7283c17cfb85e40b03cd2323a90ddc2",
}
ENGINE_DIR = DATA_DIR / "engine-1.1.0-968565b8"


def group_running_programs(records):
    """Keep one selectable entry per executable, even if it has many processes."""
    grouped = {}
    for record in records:
        path = record.get("ExecutablePath")
        name = record.get("Name")
        if not path or not name or not path.lower().endswith(".exe"):
            continue
        if Path(path).name.casefold() in {"directlane.exe", "trafikruler.exe"}:
            continue
        key = path.casefold()
        item = grouped.setdefault(key, {"path": path, "name": name, "title": "", "pids": []})
        if record.get("MainWindowTitle") and not item["title"]:
            item["title"] = str(record["MainWindowTitle"])
        if record.get("ProcessId") is not None:
            item["pids"].append(int(record["ProcessId"]))
    return sorted(grouped.values(), key=lambda item: (not bool(item["title"]), item["name"].casefold(), item["path"].casefold()))


def list_running_programs():
    script = ("[Console]::OutputEncoding=[Text.UTF8Encoding]::new($false); "
              "$titles=@{}; Get-Process | Where-Object { $_.MainWindowTitle } | "
              "ForEach-Object { $titles[[int]$_.Id]=$_.MainWindowTitle }; "
              "Get-CimInstance Win32_Process | Where-Object { $_.ExecutablePath -like '*.exe' } | "
              "ForEach-Object { [pscustomobject]@{ Name=$_.Name; ProcessId=$_.ProcessId; "
              "ExecutablePath=$_.ExecutablePath; MainWindowTitle=$titles[[int]$_.ProcessId] } } | "
              "ConvertTo-Json -Compress")
    result = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
                            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=20,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or "Could not list running programs.")
    if not result.stdout.strip():
        return []
    records = json.loads(result.stdout)
    if isinstance(records, dict):
        records = [records]
    return group_running_programs(records)


def checked_executable(value):
    path = Path(value).expanduser().resolve()
    if not path.is_file() or path.suffix.lower() != ".exe":
        raise ValueError("Select an existing .exe file.")
    return str(path)


def ensure_engine():
    if not ENGINE_ZIP.is_file() or hashlib.sha256(ENGINE_ZIP.read_bytes()).hexdigest() != ENGINE_ZIP_SHA256:
        raise RuntimeError("Bundled routing engine is missing or damaged.")
    ENGINE_DIR.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(ENGINE_ZIP) as archive:
        if not set(ENGINE_FILES).issubset(archive.namelist()):
            raise RuntimeError("Bundled routing engine is incomplete.")
        for name, expected in ENGINE_FILES.items():
            contents = archive.read(name)
            if hashlib.sha256(contents).hexdigest() != expected:
                raise RuntimeError("Bundled routing engine failed its integrity check.")
            target = ENGINE_DIR / name
            if target.is_file() and hashlib.sha256(target.read_bytes()).hexdigest() == expected:
                continue
            fd, temporary = tempfile.mkstemp(prefix="engine-", suffix=".tmp", dir=ENGINE_DIR)
            try:
                with os.fdopen(fd, "wb") as file:
                    file.write(contents)
                os.replace(temporary, target)
            finally:
                if os.path.exists(temporary):
                    os.unlink(temporary)
    return str(ENGINE_DIR / "TrafikRuler.exe")


def _atomic_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix="settings-", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as file:
            json.dump(value, file, ensure_ascii=False, indent=2)
            file.flush()
            os.fsync(file.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def configured_rules(settings, apps, managed_ids, adapter_id, adapter_name):
    if not isinstance(settings, dict) or not isinstance(settings.get("Rules", []), list):
        raise ValueError("Routing engine settings have an unknown format.")
    owned = {str(item).casefold() for item in managed_ids}
    rules = [item for item in settings.get("Rules", [])
             if not isinstance(item, dict) or str(item.get("Id", "")).casefold() not in owned]
    for path, rule_id in apps.items():
        rules.append({"Id": rule_id, "ProgramPath": path, "AdapterId": adapter_id,
                      "AdapterName": adapter_name, "KillSwitch": False, "Enabled": True})
    return {**settings, "Rules": rules}


def _running_engines():
    script = ("Get-CimInstance Win32_Process -Filter \"name='TrafikRuler.exe'\" | "
              "Select-Object ProcessId,ExecutablePath | ConvertTo-Json -Compress")
    result = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
                            capture_output=True, text=True, errors="replace", timeout=15,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or "Could not inspect the routing engine.")
    if not result.stdout.strip():
        return []
    records = json.loads(result.stdout)
    return records if isinstance(records, list) else [records]


def sync_rules(state, adapter):
    helper = ensure_engine()
    apps = state.get("apps", {})
    managed_ids = state.get("managed_rule_ids", [])
    for path in apps:
        checked_executable(path)
    if SETTINGS_PATH.exists():
        settings = json.loads(SETTINGS_PATH.read_text(encoding="utf-8-sig"))
    else:
        settings = {}
    updated = configured_rules(settings, apps, managed_ids,
                               adapter["interface_guid"], adapter["interface_name"])
    running = _running_engines()
    for process in running:
        image = process.get("ExecutablePath")
        if not image or Path(image).resolve() != Path(helper):
            raise RuntimeError("Another routing engine instance is running. Close it before applying rules.")
    if SETTINGS_PATH.exists() and not SETTINGS_PATH.with_suffix(".json.directlane-backup").exists():
        shutil.copy2(SETTINGS_PATH, SETTINGS_PATH.with_suffix(".json.directlane-backup"))
    for process in running:
        result = subprocess.run(["taskkill.exe", "/PID", str(process["ProcessId"]), "/F"],
                                capture_output=True, text=True, errors="replace", timeout=10,
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if result.returncode:
            raise RuntimeError(result.stderr.strip() or "Could not restart the routing engine.")
    deadline = time.monotonic() + 5
    while _running_engines() and time.monotonic() < deadline:
        time.sleep(0.1)
    if _running_engines():
        raise RuntimeError("Routing engine did not stop.")
    _atomic_json(SETTINGS_PATH, updated)
    if apps or running:
        process = subprocess.Popen([helper, "--minimized"], cwd=str(Path(helper).parent),
                                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        time.sleep(1)
        if process.poll() is not None:
            raise RuntimeError("Routing engine did not start. Check its log and try Apply rules again.")


def add_app(state, executable):
    path = checked_executable(executable)
    apps = state.setdefault("apps", {})
    if not any(existing.casefold() == path.casefold() for existing in apps):
        rule_id = str(uuid.uuid4())
        apps[path] = rule_id
        state.setdefault("managed_rule_ids", []).append(rule_id)
    return path


def remove_app(state, executable):
    state.setdefault("apps", {}).pop(executable)
