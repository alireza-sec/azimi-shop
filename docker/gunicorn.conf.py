"""One worker by default for the current single-container SQLite deployment."""
import os

bind = '0.0.0.0:8000'
workers = int(os.environ.get('WEB_CONCURRENCY', '1'))
worker_class = 'gthread'
threads = int(os.environ.get('GUNICORN_THREADS', '4'))
timeout = int(os.environ.get('GUNICORN_TIMEOUT', '60'))
graceful_timeout = 30
keepalive = 5
accesslog = '-'
errorlog = '-'
capture_output = True
control_socket_disable = True
# Django handles proxy trust explicitly; Gunicorn must not trust it independently.
forwarded_allow_ips = ''
