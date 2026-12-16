# syntax=docker/dockerfile:1
FROM python:3.13-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    DJANGO_DEBUG=false \
    DJANGO_DB_PATH=/data/db.sqlite3 \
    DJANGO_MEDIA_ROOT=/data/media

WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY --chmod=u=rwX,go=rX . .
# Build assets without embedding a runtime secret or requiring a database.
RUN DJANGO_SECRET_KEY=build-only-static-collection-key python manage.py collectstatic --noinput \
    && groupadd --gid 10001 shop \
    && useradd --uid 10001 --gid shop --create-home --shell /usr/sbin/nologin shop \
    && mkdir -p /data/media \
    && chown -R shop:shop /data

USER shop
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=60s --retries=3 \
    CMD ["python", "/app/docker/healthcheck.py"]
ENTRYPOINT ["python", "/app/docker/entrypoint.py"]
CMD ["gunicorn", "--config", "docker/gunicorn.conf.py", "config.wsgi:application"]
