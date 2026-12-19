#!/usr/bin/env python3
"""DuckDNS IPv4 updater. Credentials stay in a private local file."""
import argparse
import getpass
import json
import os
from pathlib import Path
import re
import stat
import sys
import warnings
import tempfile
from urllib.parse import urlencode
from urllib.request import build_opener, HTTPRedirectHandler, ProxyHandler

CONFIG = Path.home() / ".config" / "arroyobeers-fit" / "duckdns.json"
ENDPOINT = "https://www.duckdns.org/update"


def normalize_domain(value):
    if not isinstance(value, str):
        raise ValueError("Nombre de DuckDNS inválido.")
    name = value.strip().lower().removesuffix(".duckdns.org")
    if not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", name):
        raise ValueError("Nombre de DuckDNS inválido.")
    return name


def validate_token(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9-]{16,128}", value):
        raise ValueError("Formato de token inválido.")
    return value


def read_config(path=CONFIG):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    with os.fdopen(fd, "r", encoding="utf-8") as file:
        info = os.fstat(file.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
            raise ValueError("Configuración no privada; revisa permisos 0600.")
        if info.st_size > 4096:
            raise ValueError("Configuración demasiado grande.")
        data = json.load(file)
    return normalize_domain(data["domain"]), validate_token(data["token"])


def save_config(domain, token, path=CONFIG):
    domain, token = normalize_domain(domain), validate_token(token)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if path.parent.stat().st_uid != os.getuid() or path.parent.stat().st_mode & 0o077:
        raise ValueError("El directorio debe ser privado (0700).")
    fd, temp = tempfile.mkstemp(prefix=".duckdns-", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as file:
            json.dump({"domain": domain, "token": token}, file)
        os.replace(temp, path)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def update(domain, token, opener=None):
    domain, token = normalize_domain(domain), validate_token(token)
    # Omit IP: DuckDNS detects the outgoing IPv4. No provider redirects or proxies.
    url = ENDPOINT + "?" + urlencode({"domains": domain, "token": token})
    opener = opener or build_opener(ProxyHandler({}), NoRedirect())
    try:
        with opener.open(url, timeout=20) as response:
            return response.status == 200 and response.read(64).strip() == b"OK"
    except Exception:
        # Never log a network exception: it may contain a URL with the token.
        return False


def main():
    parser = argparse.ArgumentParser(description="Actualizar el DNS dinámico de Arroyobeers-fit")
    parser.add_argument("--configure", action="store_true", help="Guardar o renovar la configuración privada")
    args = parser.parse_args()
    try:
        if args.configure:
            if not sys.stdin.isatty():
                raise ValueError("Se requiere una terminal interactiva.")
            name = input("Subdominio [arroyobeers-fit]: ").strip() or "arroyobeers-fit"
            with warnings.catch_warnings():
                warnings.simplefilter("error", getpass.GetPassWarning)
                token = getpass.getpass("Token DuckDNS (no se mostrará): ").strip()
            save_config(name, token)
            print("Configuración privada guardada.")
            return 0
        domain, token = read_config()
        if update(domain, token):
            print("DuckDNS: OK")
            return 0
        print("DuckDNS: actualización fallida. Comprueba dominio, token o conexión.")
        return 1
    except (OSError, ValueError, KeyError, TypeError, getpass.GetPassWarning):
        print("DuckDNS: configuración ausente o inválida. Usa --configure y revisa permisos.")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
