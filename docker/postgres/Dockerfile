# syntax=docker/dockerfile:1
FROM postgres:17-alpine

COPY --chmod=0644 init-shop.sql /docker-entrypoint-initdb.d/
