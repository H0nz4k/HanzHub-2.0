#!/usr/bin/env python3
"""HUB2: přidá Rádio Helax do Dashboardu a do předvoleb 7″ infoLCD."""
import argparse
from contextlib import ExitStack
import json
import os
from pathlib import Path
import stat
import subprocess
import tempfile
import time
from http.client import HTTPConnection

WEB = Path("/etc/hanzhub/radio/stations.json")
LCD = Path("/var/lib/hanzhub/infolcd-radio/state.json")
UNIT = "hanzhub-infolcd-radio.service"
API = {WEB: (4001, "/api/radio/stations"), LCD: (4020, "/api/radio/status")}
# Samostatná kopie pro spuštění bez checkoutu celého repozitáře.
HELAX = {
    "id": "helax",
    "name": "Rádio Helax",
    "urls": [
        "https://playerservices.streamtheworld.com/api/livestream-redirect/RADIO_HELAX_128.aac",
        "https://ice2.radia.cz/helax128.aac",
    ],
}


def status(path):
    port, route = API[path]
    conn = HTTPConnection("127.0.0.1", port, timeout=3)
    try:
        conn.request("GET", route)
        response = conn.getresponse()
        if response.status != 200:
            raise RuntimeError(f"{route} vrátil HTTP {response.status}")
        return json.load(response)
    finally:
        conn.close()


def identities(config):
    stations = config["stations"]
    if not isinstance(stations, list):
        raise ValueError("Neznámý formát seznamu stanic.")
    return [(s["id"], s["name"]) for s in stations]


def merged(path, contents):
    config = json.loads(contents)
    items = identities(config)
    found = False
    for pos, (key, name) in enumerate(items):
        row = config["stations"][pos]
        if key == HELAX["id"] or "helax" in name.casefold() or set(row.get("urls", [])) & set(HELAX["urls"]):
            if (found or not all(row.get(k) == v for k, v in HELAX.items())
                    or (path == LCD and pos >= 4)):
                raise ValueError(f"{path} už obsahuje jinou nebo skrytou předvolbu Helax.")
            found = True
    if found:
        return contents
    if path == LCD and len(items) >= 4:
        raise ValueError("Čtyři viditelné předvolby infoLCD jsou obsazené. Žádnou neskryji.")
    config["stations"].append(HELAX)
    return (json.dumps(config, ensure_ascii=False, indent=2) + "\n").encode()


def read(path):
    if path.resolve(strict=True) != path or not path.is_file() or path.stat().st_nlink != 1:
        raise ValueError(f"Neočekávaný typ souboru {path}")
    return path.read_bytes()


def replace(path, expected, data):
    info = path.stat()
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        stage = Path(tmp.name)
        try:
            tmp.write(data)
            tmp.flush()
            os.fchown(tmp.fileno(), info.st_uid, info.st_gid)
            os.fchmod(tmp.fileno(), stat.S_IMODE(info.st_mode) & 0o777)
            os.fsync(tmp.fileno())
            if read(path) != expected:
                raise RuntimeError(f"{path} se během úpravy změnil.")
            os.replace(stage, path)
        finally:
            stage.unlink(missing_ok=True)


def service(action):
    subprocess.run(["systemctl", action, UNIT], check=True)


def undo(path, original, staged):
    current = read(path)
    if current == original:
        return
    if path == LCD and current != staged:
        # Služba může při ukončení přepsat stav nebo změnit formát JSON.
        config = json.loads(current)
        if config["stations"] != json.loads(staged)["stations"]:
            raise RuntimeError(f"Seznam v {path} se změnil, zkontrolujte zálohu.")
        config["stations"].pop()
        original = (json.dumps(config, ensure_ascii=False, indent=2) + "\n").encode()
    replace(path, current if path == LCD else staged, original)


def verify(path, data):
    expected = json.loads(data)
    for _ in range(20):
        try:
            live = status(path)
            if identities(live) == identities(expected):
                source = read(path) if path == LCD else json.dumps(live).encode()
                if merged(path, source) == source:
                    return
        except ConnectionError:
            pass
        time.sleep(0.25)
    raise RuntimeError(f"API nepotvrdilo nové stanice pro {path}.")


def run(apply):
    before = {p: read(p) for p in (WEB, LCD)}
    after = {p: merged(p, data) for p, data in before.items()}
    for p in before:
        live = status(p)
        if identities(live) != identities(json.loads(before[p])):
            raise RuntimeError(f"Živý seznam nesouhlasí s {p}.")
        print(p, "→", ", ".join(name for _, name in identities(json.loads(after[p]))))
    if after == before:
        for path in after:
            verify(path, after[path])
        print("Rádio Helax už je v obou seznamech.")
        return
    if not apply:
        print("Pouze kontrola. Pro zápis použijte --apply.")
        return
    if os.geteuid() != 0:
        raise PermissionError("Zápis vyžaduje oprávnění správce.")
    restart = before[LCD] != after[LCD]
    if restart:
        service("is-active")
        radio = status(LCD)
        if radio.get("playing") is not False or radio.get("starting") is not False:
            raise RuntimeError("Počkejte, až bude přehrávač infoLCD zastavený.")
    folder = Path(tempfile.mkdtemp(prefix="radio-helax-", dir="/var/backups"))
    print("Záloha", folder)
    with ExitStack() as rollback:
        if restart:
            service("stop")
            rollback.callback(service, "start")
            # Při ukončení může přehrávač uložit poslední nastavení.
            before[LCD] = read(LCD)
            after[LCD] = merged(LCD, before[LCD])
        for path, old in before.items():
            if old != after[path]:
                (folder / path.name).write_bytes(old)
                replace(path, old, after[path])
                rollback.callback(undo, path, old, after[path])
        if restart:
            rollback.callback(service, "stop")
            service("start")
        for path in after:
            verify(path, after[path])
        rollback.pop_all()
    print("Dashboard i infoLCD potvrzují Rádio Helax.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="uložit změny po kontrole")
    try:
        run(parser.parse_args().apply)
    except (OSError, ValueError, KeyError, TypeError, RuntimeError, subprocess.CalledProcessError) as error:
        raise SystemExit(f"Úprava nedokončena. {error}") from None
