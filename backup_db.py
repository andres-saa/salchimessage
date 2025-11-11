#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import os, sys, subprocess, datetime, shutil, tempfile, pathlib
from pathlib import Path
from typing import Optional, List
try:
    from dotenv import load_dotenv
except Exception:
    load_dotenv = lambda *a, **k: None
try:
    import requests
except Exception:
    requests = None  # subidas opcionales

load_dotenv()

# ----- Config -----
POSTGRES_USER = os.getenv("POSTGRES_USER", "postgres")
POSTGRES_PASSWORD = os.getenv("POSTGRES_PASSWORD", "postgres")
POSTGRES_DB = os.getenv("POSTGRES_DB", "mydb")
POSTGRES_HOST = os.getenv("POSTGRES_HOST", "localhost")
POSTGRES_PORT = os.getenv("POSTGRES_PORT", "5432")
POSTGRES_CONTAINER = os.getenv("POSTGRES_CONTAINER")  # si usas docker

BACKUPS_DIR = Path(os.getenv("BACKUPS_DIR", "./backups")).resolve()
BACKEND_BASE = os.getenv("BACKEND_BASE", "https://backend.salchimonster.com").rstrip("/")
PROJECT_ID = os.getenv("PROJECT_ID")
API_TOKEN = os.getenv("API_TOKEN")  # opcional

def which(cmd: str) -> Optional[str]:
    return shutil.which(cmd)

def ensure_dir(p: Path):
    p.mkdir(parents=True, exist_ok=True)

def run(cmd: List[str], env=None, check=True, capture=False):
    print("→", " ".join(cmd))
    return subprocess.run(cmd, check=check, env=env, capture_output=capture, text=True)

def have_docker() -> bool:
    return which("docker") is not None

def dump_with_docker(container: str, db: str, user: str, password: str) -> Path:
    ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    ensure_dir(BACKUPS_DIR)
    out = BACKUPS_DIR / f"{db}_{ts}.dump"

    tmp_path_in_container = f"/tmp/{db}_{ts}.dump"
    # 1) pg_dump dentro del contenedor
    env = os.environ.copy()
    env["PGPASSWORD"] = password
    cmd_dump = [
        "docker", "exec", "-e", f"PGPASSWORD={password}", "-i", container,
        "pg_dump", "-Fc",
        "-U", user, "-h", "localhost", "-p", "5432", "-d", db,
        "-f", tmp_path_in_container
    ]
    run(cmd_dump, env=env)

    # 2) copiar al host
    run(["docker", "cp", f"{container}:{tmp_path_in_container}", str(out)])

    # 3) limpiar tmp en el contenedor
    run(["docker", "exec", container, "sh", "-lc", f"rm -f {tmp_path_in_container} || true"], check=False)
    return out

def dump_with_local_tools(db: str, user: str, password: str, host: str, port: str) -> Path:
    if which("pg_dump") is None:
        print("✖ No se encontró 'pg_dump' en el PATH y no se especificó contenedor Docker.")
        sys.exit(1)
    ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    ensure_dir(BACKUPS_DIR)
    out = BACKUPS_DIR / f"{db}_{ts}.dump"

    env = os.environ.copy()
    env["PGPASSWORD"] = password
    cmd = [
        "pg_dump", "-Fc",
        "-U", user, "-h", host, "-p", str(port), "-d", db,
        "-f", str(out)
    ]
    run(cmd, env=env)
    return out

def upload_to_backend(file_path: Path) -> bool:
    if not PROJECT_ID:
        print("ℹ PROJECT_ID no configurado; omito subida.")
        return False
    if requests is None:
        print("ℹ 'requests' no instalado; omito subida.")
        return False
    url = f"{BACKEND_BASE}/projects/{PROJECT_ID}/db/upload"
    headers = {}
    if API_TOKEN:
        headers["Authorization"] = f"Bearer {API_TOKEN}"
    files = {"file": (file_path.name, open(file_path, "rb"), "application/octet-stream")}
    print(f"→ Subiendo a {url} ...")
    r = requests.post(url, headers=headers, files=files, timeout=300)
    if r.status_code >= 200 and r.status_code < 300:
        print("✅ Subida exitosa.")
        return True
    print(f"✖ Error al subir ({r.status_code}): {r.text[:500]}")
    return False

def main():
    print("=== BACKUP DB ===")
    if POSTGRES_CONTAINER and have_docker():
        dump = dump_with_docker(POSTGRES_CONTAINER, POSTGRES_DB, POSTGRES_USER, POSTGRES_PASSWORD)
    else:
        dump = dump_with_local_tools(POSTGRES_DB, POSTGRES_USER, POSTGRES_PASSWORD, POSTGRES_HOST, POSTGRES_PORT)

    print(f"✅ Backup listo: {dump}")
    upload_to_backend(dump)

if __name__ == "__main__":
    main()
