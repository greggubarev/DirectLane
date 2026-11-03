"""Select applications and configure the packet router in this process."""

import json
from pathlib import Path
import subprocess
import uuid

from packet_router import ROUTER


def group_running_programs(records):
    grouped = {}
    for record in records:
        path = record.get("ExecutablePath")
        name = record.get("Name")
        if not path or not name or not path.lower().endswith(".exe"):
            continue
        if Path(path).name.casefold() == "directlane.exe":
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


def sync_rules(state, adapter, reconnect=False):
    apps = state.get("apps", {})
    for path in apps:
        checked_executable(path)
    if apps:
        args = (apps, adapter["interface_index"], adapter["interface_ip"], adapter.get("interface_ip6"))
        if reconnect:
            ROUTER.configure(*args, reconnect=True)
        else:
            ROUTER.configure(*args)
    else:
        ROUTER.stop()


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
