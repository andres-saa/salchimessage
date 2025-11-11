#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import os, sys, subprocess, shutil, tempfile
from pathlib import Path
from typing import Optional, List, Tuple

try:
    from dotenv import load_dotenv
except Exception:
    load_dotenv = lambda *a, **k: None
try:
    import requests
except Exception:
    requests = None

load_dotenv()

# ===== Config =====
POSTGRES_USER      = os.getenv("POSTGRES_USER", "postgres")
POSTGRES_PASSWORD  = os.getenv("POSTGRES_PASSWORD", "postgres")
POSTGRES_DB        = os.getenv("POSTGRES_DB", "mydb")
POSTGRES_HOST      = os.getenv("POSTGRES_HOST", "localhost")
POSTGRES_PORT      = os.getenv("POSTGRES_PORT", "5432")
POSTGRES_CONTAINER = os.getenv("POSTGRES_CONTAINER")  # si usas docker

BACKUPS_DIR   = Path(os.getenv("BACKUPS_DIR", "./backups")).resolve()
BACKEND_BASE  = os.getenv("BACKEND_BASE", "https://backend.salchimonster.com").rstrip("/")
PROJECT_ID    = os.getenv("PROJECT_ID")
API_TOKEN     = os.getenv("API_TOKEN")  # opcional

# Control de sudo/auto-reintentos
AUTO_SUDO             = os.getenv("AUTO_SUDO", "1") == "1"  # reintentar con sudo si hay error de permisos
ALLOW_START_CONTAINER = os.getenv("ALLOW_START_CONTAINER", "0") == "1"  # intentar docker start si está parado

IS_LINUX = sys.platform.startswith("linux")

# ===== Utilidades =====
def which(cmd: str) -> Optional[str]:
    return shutil.which(cmd)

def have_docker() -> bool:
    return which("docker") is not None

def have_sudo() -> bool:
    return which("sudo") is not None

def looks_like_perm_error(text: str) -> bool:
    if not text:
        return False
    t = text.lower()
    return (
        "permission denied" in t
        or "got permission denied while trying to connect to the docker daemon socket" in t
        or "dial unix /var/run/docker.sock: connect: permission denied" in t
        or "are you trying to connect to a tls-enabled daemon without tls" in t
        or "operation not permitted" in t
    )

def _print_streams(p: subprocess.CompletedProcess):
    if p.stdout:
        sys.stdout.write(p.stdout)
    if p.stderr:
        sys.stderr.write(p.stderr)

def run_cmd(
    cmd: List[str],
    env: Optional[dict] = None,
    try_sudo_for: Optional[List[str]] = None,
    preserve_env_vars: Optional[List[str]] = None,
    check: bool = True,
) -> subprocess.CompletedProcess:
    """
    Ejecuta un comando:
      1) intenta sin sudo
      2) si falla por permisos y AUTO_SUDO y estamos en Linux y existe sudo:
            reintenta con sudo (y --preserve-env=VAR por cada variable crítica)
    """
    try_sudo_for = try_sudo_for or []
    preserve_env_vars = preserve_env_vars or []

    # Primer intento (sin sudo)
    print("→", " ".join(cmd))
    p = subprocess.run(cmd, env=env, text=True, capture_output=True)
    if p.returncode == 0:
        _print_streams(p)
        return p

    # Mostrar error del primer intento
    _print_streams(p)

    need_sudo = (
        IS_LINUX
        and AUTO_SUDO
        and have_sudo()
        and (looks_like_perm_error(p.stderr) or looks_like_perm_error(p.stdout))
    )

    # Solo intentamos sudo si el binario principal está marcado
    if need_sudo and any(cmd[0] == binname for binname in try_sudo_for):
        sudo_cmd = ["sudo"]
        # Preservamos variables necesarias (por ejemplo, PGPASSWORD) con un flag por variable
        for var in preserve_env_vars:
            sudo_cmd += [f"--preserve-env={var}"]
        sudo_cmd += cmd

        print("↻ Reintentando con sudo:", " ".join(sudo_cmd))
        p2 = subprocess.run(sudo_cmd, env=env, text=True, capture_output=True)
        _print_streams(p2)
        if check and p2.returncode != 0:
            raise subprocess.CalledProcessError(p2.returncode, sudo_cmd, p2.stdout, p2.stderr)
        return p2

    if check:
        raise subprocess.CalledProcessError(p.returncode, cmd, p.stdout, p.stderr)
    return p

def ensure_container_running(container: str) -> Tuple[bool, Optional[str]]:
    """
    Verifica que el contenedor exista y esté corriendo. Si ALLOW_START_CONTAINER=1, intenta arrancarlo.
    Importante: usa run_cmd para que escale a sudo si hace falta.
    """
    # Comprobar existencia del contenedor
    info = run_cmd(
        ["docker", "inspect", container],
        try_sudo_for=["docker"],
        check=False
    )
    if info.returncode != 0:
        return False, f"✖ El contenedor '{container}' no existe (docker inspect falló)."

    # ¿Está corriendo?
    state = run_cmd(
        ["docker", "inspect", "-f", "{{.State.Running}}", container],
        try_sudo_for=["docker"],
        check=False
    )
    running = (state.returncode == 0 and "true" in (state.stdout or "").lower())
    if running:
        return True, None

    if not ALLOW_START_CONTAINER:
        return False, f"✖ El contenedor '{container}' no está corriendo. Activa ALLOW_START_CONTAINER=1 para intentar iniciar automáticamente."

    # Intentar iniciar
    try:
        run_cmd(["docker", "start", container], try_sudo_for=["docker"])
    except subprocess.CalledProcessError:
        return False, f"✖ No se pudo iniciar el contenedor '{container}'."

    # Verificar de nuevo
    state2 = run_cmd(
        ["docker", "inspect", "-f", "{{.State.Running}}", container],
        try_sudo_for=["docker"],
        check=False
    )
    running2 = (state2.returncode == 0 and "true" in (state2.stdout or "").lower())
    if running2:
        print(f"✅ Contenedor '{container}' iniciado.")
        return True, None
    return False, f"✖ El contenedor '{container}' sigue sin correr tras intentar iniciarlo."

# ===== Descarga desde backend =====
def download_from_backend() -> Path:
    if requests is None:
        print("✖ 'requests' no está instalado. Instálalo para descargar del backend.")
        sys.exit(1)
    if not PROJECT_ID:
        print("✖ PROJECT_ID no configurado.")
        sys.exit(1)
    url = f"{BACKEND_BASE}/projects/{PROJECT_ID}/db/download"
    headers = {}
    if API_TOKEN:
        headers["Authorization"] = f"Bearer {API_TOKEN}"
    print(f"→ Descargando desde {url} ...")
    r = requests.get(url, headers=headers, timeout=300, stream=True)
    if 200 <= r.status_code < 300:
        tmp = Path(tempfile.gettempdir()) / f"restore_{PROJECT_ID}.dump"
        with open(tmp, "wb") as f:
            for chunk in r.iter_content(1024 * 1024):
                if chunk:
                    f.write(chunk)
        print(f"✅ Descarga lista: {tmp}")
        return tmp
    print(f"✖ Error al descargar ({r.status_code}): {r.text[:500]}")
    sys.exit(1)

# ===== Restauración con Docker =====
def restore_with_docker(container: str, dump_path: Path, db: str, user: str, password: str):
    ok, reason = ensure_container_running(container)
    if not ok:
        print(reason)
        sys.exit(1)

    tmp_in = f"/tmp/{dump_path.name}"

    # 1) copiar al contenedor
    run_cmd(
        ["docker", "cp", str(dump_path), f"{container}:{tmp_in}"],
        try_sudo_for=["docker"]
    )

    # 2) restaurar (pasamos PGPASSWORD a través de -e y también preservamos por si sudo)
    env = os.environ.copy()
    env["PGPASSWORD"] = password
    run_cmd(
        [
            "docker", "exec", "-e", f"PGPASSWORD={password}", "-i", container,
            "pg_restore",
            "--clean", "--if-exists",
            "--no-owner", "--no-privileges",
            "-U", user, "-h", "localhost", "-p", "5432",
            "-d", db,
            tmp_in
        ],
        env=env,
        try_sudo_for=["docker"],
        preserve_env_vars=["PGPASSWORD"]
    )

    # 3) limpiar
    run_cmd(
        ["docker", "exec", container, "sh", "-lc", f"rm -f {tmp_in} || true"],
        try_sudo_for=["docker"],
        check=False
    )

# ===== Restauración con herramientas locales =====
def restore_with_local_tools(dump_path: Path, db: str, user: str, password: str, host: str, port: str):
    if which("pg_restore") is None:
        print("✖ No se encontró 'pg_restore' en el PATH y no se especificó contenedor Docker.")
        sys.exit(1)
    env = os.environ.copy()
    env["PGPASSWORD"] = password
    run_cmd(
        [
            "pg_restore",
            "--clean", "--if-exists",
            "--no-owner", "--no-privileges",
            "-U", user, "-h", host, "-p", str(port),
            "-d", db,
            str(dump_path)
        ],
        env=env,
        try_sudo_for=["pg_restore"],
        preserve_env_vars=["PGPASSWORD"]
    )

# ===== Utilidad para seleccionar dump local =====
def pick_latest_local_dump() -> Optional[Path]:
    if not BACKUPS_DIR.exists():
        return None
    files = sorted(BACKUPS_DIR.glob("*.dump"), key=lambda p: p.stat().st_mtime, reverse=True)
    return files[0] if files else None

def usage_and_exit():
    print(
        "Uso:\n"
        "  python restore_db.py <ruta_al_dump>         # usar un archivo local\n"
        "  python restore_db.py --latest                # usar el último .dump en BACKUPS_DIR\n"
        "  python restore_db.py --from-backend          # descargar del backend y restaurar\n\n"
        "Variables .env útiles:\n"
        "  POSTGRES_CONTAINER (si usas docker)\n"
        "  POSTGRES_USER, POSTGRES_PASSWORD, POSTGRES_DB, POSTGRES_HOST, POSTGRES_PORT\n"
        "  BACKEND_BASE, PROJECT_ID, API_TOKEN, BACKUPS_DIR\n"
        "  AUTO_SUDO=1 (por defecto) para reintentar con sudo si hay error de permisos\n"
        "  ALLOW_START_CONTAINER=1 para intentar 'docker start' si el contenedor está detenido\n"
    )
    sys.exit(1)

def main():
    print("=== RESTORE DB ===")
    if len(sys.argv) != 2:
        usage_and_exit()
    arg = sys.argv[1].strip()

    if arg == "--from-backend":
        dump_path = download_from_backend()
    elif arg == "--latest":
        dump_path = pick_latest_local_dump()
        if not dump_path:
            print("✖ No hay dumps locales en BACKUPS_DIR.")
            sys.exit(1)
        print(f"→ Usando dump local: {dump_path}")
    else:
        dump_path = Path(arg).resolve()
        if not dump_path.exists():
            print(f"✖ No existe el archivo: {dump_path}")
            sys.exit(1)

    if POSTGRES_CONTAINER:
        if not have_docker():
            print("✖ POSTGRES_CONTAINER está definido pero 'docker' no está disponible en PATH.")
            sys.exit(1)
        restore_with_docker(POSTGRES_CONTAINER, dump_path, POSTGRES_DB, POSTGRES_USER, POSTGRES_PASSWORD)
    else:
        restore_with_local_tools(dump_path, POSTGRES_DB, POSTGRES_USER, POSTGRES_PASSWORD, POSTGRES_HOST, POSTGRES_PORT)

    print("✅ Restore completado.")

if __name__ == "__main__":
    main()
