import os

if os.getenv("DJANGO_PUBLIC_API") != "1" or os.getenv("DJANGO_DEBUG", "0") != "0":
    raise RuntimeError("API service requires DJANGO_PUBLIC_API=1 and DJANGO_DEBUG=0")

# Private upstream. Do not bind to LAN or WAN, and never broaden forwarded_allow_ips.
bind = "127.0.0.1:8000"
workers = 1
worker_class = "sync"
timeout = 60
graceful_timeout = 30
forwarded_allow_ips = "127.0.0.1"
secure_scheme_headers = {"X-FORWARDED-PROTO": "https"}
# Avoid URLs, credentials, query strings and personal identifiers in access logs.
accesslog = None
errorlog = "-"
