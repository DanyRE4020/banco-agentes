"""Genera la configuración local de un clon nuevo con contraseñas independientes."""
import argparse
import os
import re
import secrets
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", default="banca-inteligente")
    parser.add_argument("--db-port", type=int, default=55433)
    args = parser.parse_args()
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]*", args.project):
        parser.error("El proyecto debe usar minúsculas, números, guiones o guiones bajos.")
    if not 1024 <= args.db_port <= 65535:
        parser.error("El puerto debe estar entre 1024 y 65535.")

    path = ROOT / ".banca-local.env"
    values = {
        "COMPOSE_PROJECT_NAME": args.project,
        "BANCO_COMPOSE_ENV_FILE": path.name,
        "POSTGRES_DB": "banco",
        "POSTGRES_USER": "banco_admin",
        "POSTGRES_PASSWORD": secrets.token_urlsafe(32),
        "POSTGRES_PORT": args.db_port,
        "APP_DB_HOST": "127.0.0.1",
        "APP_DB_PORT": args.db_port,
        "APP_DB_NAME": "banco",
        "APP_DB_USER": "banco_lectura",
        "APP_DB_PASSWORD": secrets.token_urlsafe(32),
        "BANCO_CLIENT_DB_PASSWORD": secrets.token_urlsafe(32),
        "BANCO_USERS_FILE": "config/auth_users.local.json",
    }
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        print("Ya existe .banca-local.env. Se conserva la configuración del clon.")
        return
    with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
        handle.writelines(f"{key}={value}\n" for key, value in values.items())
    print("Configuración creada en .banca-local.env. Las contraseñas se guardaron sin mostrarse.")


if __name__ == "__main__":
    main()
