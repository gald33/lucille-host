# The hosted Capsule image (decisions/0006): lucille-host in a hosted sandbox, where `shell.run` exists.
#
# Build from the repository root, so that the host is installed from this very source:
#
#     docker build -f hosted/Dockerfile -t lucille-host-hosted .
#
# Nothing secret goes in: no pair secret, no token, no credential. The pair is made when a
# container first runs, with `lucille-host pair provisioned`, and lives in the user's state
# folder, which a provisioner keeps on a volume (hosted/README.md). tests/test_hosted_image.py
# builds this file and looks for a secret in every layer.

# Debian 12 "bookworm", slim, by digest, as Docker Hub's library/debian gave it on 2026-12-24.
# Move it with a pull request that says why, never by a tag.
ARG DEBIAN=debian:bookworm-slim@sha256:8fc23199a66929a35c183c2592c022cd5a99f07fd512fc0e1b9cee4b7329fe2c

# --- build: the host and its locked dependencies, in a virtual environment ------------------------
FROM ${DEBIAN} AS build
ENV DEBIAN_FRONTEND=noninteractive \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_NO_CACHE_DIR=1 \
    UV_PYTHON=/usr/bin/python3 \
    UV_PYTHON_DOWNLOADS=never \
    UV_PROJECT_ENVIRONMENT=/opt/lucille-host \
    UV_COMPILE_BYTECODE=0
RUN apt-get update \
 && apt-get install -y --no-install-recommends python3 python3-pip python3-venv ca-certificates \
 && rm -rf /var/lib/apt/lists/*
# The same uv the CI pins (.github/workflows/ci.yml).
RUN python3 -m pip install --break-system-packages "uv==0.11.32"
WORKDIR /src
COPY pyproject.toml uv.lock README.md LICENSE ./
COPY src ./src
# The locked dependencies and this source, installed (not editable) with no development group.
RUN uv sync --locked --no-dev --no-editable

# --- run ------------------------------------------------------------------------------------------
FROM ${DEBIAN}
ENV DEBIAN_FRONTEND=noninteractive
# A terminal toolset small enough to read in one screen; the plan adds more as it is measured.
RUN apt-get update \
 && apt-get install -y --no-install-recommends \
        python3 ca-certificates git curl less procps \
 && rm -rf /var/lib/apt/lists/*
# The browser (decisions/0007): Chromium, a virtual display for its window, and fonts for the
# scripts pages are most often written in.
RUN apt-get update \
 && apt-get install -y --no-install-recommends \
        chromium xvfb fonts-liberation fonts-noto-core \
 && rm -rf /var/lib/apt/lists/*
COPY hosted/browser /opt/lucille-browser
RUN chmod 0755 /opt/lucille-browser /opt/lucille-browser/lucille-browser \
 && chmod 0644 /opt/lucille-browser/walk.js \
 && ln -s /opt/lucille-browser/lucille-browser /usr/local/bin/lucille-browser
COPY --from=build /opt/lucille-host /opt/lucille-host

# The host's user: unprivileged, with a home and the folder the policy names. The host refuses uid
# 0 (decisions/0004), and this user can write neither the marker nor the host's own files.
RUN useradd --create-home --uid 10001 --shell /bin/bash lucille \
 && mkdir -p /home/lucille/work \
 && chown lucille:lucille /home/lucille/work
# The marker that turns hosted mode on (src/lucille_host/hosted.py): a root-owned file in a
# root-owned folder, neither writable by anyone else. Making it is a root act, done here, at build
# time; nothing the host's user or Lucille sends can make it.
RUN mkdir -p /etc/lucille-host \
 && printf 'lucille-host-hosted/1\n' > /etc/lucille-host/hosted \
 && chown root:root /etc/lucille-host /etc/lucille-host/hosted \
 && chmod 0755 /etc/lucille-host \
 && chmod 0644 /etc/lucille-host/hosted
COPY hosted/entrypoint.sh /usr/local/bin/lucille-host-hosted-entrypoint
RUN chmod 0755 /usr/local/bin/lucille-host-hosted-entrypoint \
 && ln -s /opt/lucille-host/bin/lucille-host /usr/local/bin/lucille-host

USER lucille
WORKDIR /home/lucille/work
ENV HOME=/home/lucille
ENTRYPOINT ["/usr/local/bin/lucille-host-hosted-entrypoint"]
CMD ["run"]
