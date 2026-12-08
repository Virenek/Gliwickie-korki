# Debian (glibc), bo dla Alpine/musl na aarch64 nie ma gotowych kół opencv-python-headless.
ARG BUILD_FROM=ghcr.io/home-assistant/base-debian:trixie-2026.11.1
FROM ghcr.io/astral-sh/uv:0.11.13 AS uv
FROM ${BUILD_FROM}

# Wersja dodatku = tag w repozytorium (v<version>); kod pobierany z GitHuba,
# bo kontekst budowania to tylko ten katalog.
ARG BUILD_VERSION
ARG REPO=Virenek/Gliwickie-korki

ENV UV_PYTHON_INSTALL_DIR=/opt/python \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    PYTHONUNBUFFERED=1

COPY --from=uv /uv /usr/local/bin/uv

WORKDIR /app
RUN curl -fsSL "https://github.com/${REPO}/archive/refs/tags/v${BUILD_VERSION}.tar.gz" \
        | tar -xz --strip-components=1 \
    && uv sync --frozen --no-dev \
    && rm -rf /root/.cache/uv

COPY run.sh /run.sh
RUN chmod a+x /run.sh

LABEL io.hass.version="${BUILD_VERSION}" io.hass.type="addon" io.hass.arch="aarch64|amd64"

CMD ["/run.sh"]
