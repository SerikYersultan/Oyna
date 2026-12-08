FROM postgres:17.12-alpine3.24@sha256:f9cf3e1f0066f0eb0c48707d864f0ac5941e9ff454a072077d97a4d278d07d73

# The upstream entrypoint invokes gosu only when initially running as root.
# Run as the existing PostgreSQL user and drop the unused helper.
RUN apk add --no-cache --upgrade libcrypto3=3.5.10-r0 libssl3=3.5.10-r0 libxml2=2.13.9-r5 \
    && rm /usr/local/bin/gosu
COPY --chmod=0555 20-create-app-role.sh /docker-entrypoint-initdb.d/20-create-app-role.sh
USER postgres
