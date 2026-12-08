FROM python:3.14.10-alpine3.24@sha256:5862d971d1f0ae26b258cefa4e893556b1d3aba81bd2ff30888704ad378bab67 AS python-runtime

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PSYCOPG_IMPL=c
WORKDIR /app
# The application and its test suite require PostgreSQL. Keep CPython's other
# shared-library dependencies while removing the unused SQLite extension.
RUN set -eu; \
    deps="$(apk info --depends .python-rundeps | awk '/^so:/ && $0 != "so:libsqlite3.so.0" {print}')"; \
    test -n "$deps"; \
    apk add --no-cache --upgrade libcrypto3=3.5.10-r0 libssl3=3.5.10-r0 zlib=1.4-r0 libpq=18.7-r0 $deps; \
    rm /usr/local/lib/python3.14/lib-dynload/_sqlite3.*.so; \
    apk del .python-rundeps; \
    ! apk info -e sqlite-libs
FROM python-runtime AS wheel-builder
RUN apk add --no-cache gcc=15.2.0-r5 musl-dev=1.2.6-r3 libpq-dev=18.7-r0
COPY requirements.lock requirements-build.lock ./
RUN pip install --no-cache-dir --require-hashes -r requirements-build.lock \
    && pip install --no-cache-dir --require-hashes --no-build-isolation --prefix /install -r requirements.lock

FROM python-runtime
RUN pip uninstall --yes pip
COPY --from=wheel-builder /install/ /usr/local/
RUN python -c 'from psycopg import pq; assert pq.__impl__ == "c"; assert pq.version() == 180007'
COPY . .
RUN addgroup -S oyna && adduser -S -D -H -G oyna oyna
USER oyna
CMD ["sh", "entrypoint.sh"]
