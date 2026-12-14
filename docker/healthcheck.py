"""Probe the container locally, using a Host permitted by Django."""
import os
from urllib.request import Request, urlopen


def main():
    hosts = os.environ.get('DJANGO_ALLOWED_HOSTS', 'localhost,127.0.0.1').split(',')
    host = next((h.strip().lstrip('.') for h in hosts if h.strip() and h.strip() != '*'), 'localhost')
    request = Request('http://127.0.0.1:8000/healthz/', headers={'Host': host})
    with urlopen(request, timeout=3) as response:
        if response.status != 200:
            raise SystemExit(1)


if __name__ == '__main__':
    main()
