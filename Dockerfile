# syntax=docker/dockerfile:1
FROM python:3.12-slim-trixie

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
RUN --mount=type=secret,id=build_ca,mode=0444 \
    set -eu; \
    sed -i 's|http://deb.debian.org|https://deb.debian.org|g' /etc/apt/sources.list.d/debian.sources; \
    if [ -r /run/secrets/build_ca ]; then \
        set -- -o Acquire::https::CaInfo=/run/secrets/build_ca; \
    fi; \
    apt-get "$@" -o APT::Update::Error-Mode=any update; \
    apt-get "$@" install -y --no-install-recommends libexpat1; \
    rm -rf /var/lib/apt/lists/*
COPY pyproject.toml README.md requirements.txt ./
COPY src/ src/
RUN --mount=type=secret,id=build_ca,mode=0444 \
    if [ -r /run/secrets/build_ca ]; then export PIP_CERT=/run/secrets/build_ca; fi; \
    python -m pip install --disable-pip-version-check --no-cache-dir -r requirements.txt
COPY --chown=65534:65534 configs/ configs/
USER 65534:65534
ENTRYPOINT ["geoheat"]
CMD ["validate-config"]
