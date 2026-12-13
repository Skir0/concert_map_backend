# PostgreSQL 16 for ConcertMap (docs/security/owasp-review.md, SEC-21).
#
# 1. Debian security updates are applied on build: the official image is
#    rebuilt with a delay, and Trivy found fixed HIGH vulnerabilities (glibc,
#    openssl, zstd) in it.
# 2. The server runs as the unprivileged user "postgres" from the start. The
#    official entrypoint switches from root with gosu only when started as root,
#    so gosu is not needed and is removed: the binary is built with an old Go
#    and Trivy reports CRITICAL/HIGH stdlib vulnerabilities in it.
FROM postgres:16

RUN apt-get update \
    && apt-get upgrade -y --no-install-recommends \
    && rm -rf /var/lib/apt/lists/* \
    && rm -f /usr/local/bin/gosu

# The data directory and the socket directory belong to postgres (uid 999) in
# the base image, and a volume initialised by the official image is owned by
# the same uid, so existing databases keep working.
USER postgres
