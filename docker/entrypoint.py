"""Prepare the writable database for server starts; exec the requested command."""
import os
from pathlib import Path
import subprocess
import sys


def main(args):
    if not args:
        raise SystemExit('No container command supplied.')
    server = args[0] == 'gunicorn' or ('manage.py' in args and 'runserver' in args)
    if server:
        if os.environ.get('DJANGO_DB_ENGINE', 'sqlite') == 'sqlite':
            database = Path(os.environ.get('DJANGO_DB_PATH', '/data/db.sqlite3'))
            database.parent.mkdir(parents=True, exist_ok=True)
            if not os.access(database.parent, os.W_OK):
                raise SystemExit(f'Database directory must be writable by container user 10001: {database.parent}')
        Path(os.environ.get('DJANGO_MEDIA_ROOT', '/data/media')).mkdir(parents=True, exist_ok=True)
        if os.environ.get('RUN_MIGRATIONS', 'true').lower() in {'1', 'true', 'yes'}:
            subprocess.run([sys.executable, 'manage.py', 'migrate', '--noinput'], check=True)
    os.execvp(args[0], args)


if __name__ == '__main__':
    main(sys.argv[1:])
