# Container build of the DeepSeek Harness privacy fork; the supported way to run this repository.

ARG NODE_IMAGE=docker.io/library/node@sha256:e4f49ad0dd127a272ed5999706cfe7ce502759c27bae6eb4d9e18e748368ea21
ARG PNPM_VERSION=11.28.5

# Build stage: package downloads, the musl toolchain, and the build cache stay here.
FROM ${NODE_IMAGE} AS build
ARG PNPM_VERSION
RUN apt-get update \
 && apt-get install -y --no-install-recommends musl-tools \
 && rm -rf /var/lib/apt/lists/*
RUN npm install --global --no-fund --no-audit "pnpm@${PNPM_VERSION}"
WORKDIR /opt/dsh
COPY . .
# The build context excludes .git; the host supplies the commit and privacy tag description.
ARG DSH_CLIENT_COMMIT_HASH=
ARG DSH_PRIVACY_GIT_DESCRIBE=
ENV DSH_CLIENT_COMMIT_HASH=${DSH_CLIENT_COMMIT_HASH} \
    DSH_PRIVACY_GIT_DESCRIBE=${DSH_PRIVACY_GIT_DESCRIBE}
# CI=true keeps pnpm non-interactive and skips the git-hook installer.
# The final native build adds the static Landlock launcher, so the shell sandbox works inside the container.
RUN : "${DSH_PRIVACY_GIT_DESCRIBE:?pass --build-arg DSH_PRIVACY_GIT_DESCRIBE from git describe}" \
 && CI=true pnpm install --frozen-lockfile \
 && pnpm run build:artifacts \
 && node --import tsx/esm native/system/scripts/build.ts

# Minimal glibc runtime. Compilers, headers and optional desktop tools stay outside the Cell.
FROM docker.io/library/node@sha256:9f7e96684f3146f7232caa302555b8a53d7ae7354f041d5425ca62fcbe47e1ed
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates curl git python3-venv && rm -rf /var/lib/apt/lists/* && install -d -o node -g node /state/dsh /cache /workspace
COPY --from=build /usr/local/lib/node_modules/pnpm /usr/local/lib/node_modules/pnpm
RUN ln -s ../lib/node_modules/pnpm/bin/pnpm.mjs /usr/local/bin/pnpm && pnpm --version
COPY --from=build /opt/dsh /opt/dsh
USER node
ENV HOME=/home/node \
    DSH_HOME=/state/dsh \
    DSH_PERMISSION_MODE=danger-full-access \
    XDG_CACHE_HOME=/cache \
    XDG_CONFIG_HOME=/home/node/.config \
    XDG_DATA_HOME=/home/node/.local/share \
    XDG_STATE_HOME=/home/node/.local/state \
    NPM_CONFIG_PREFIX=/home/node/.local \
    NPM_CONFIG_CACHE=/cache/npm \
    pnpm_config_store_dir=/cache/pnpm \
    PNPM_HOME=/home/node/.local/share/pnpm \
    UV_TOOL_BIN_DIR=/home/node/.local/bin \
    PATH=/home/node/.local/bin:/home/node/.local/share/pnpm/bin:/home/node/.local/share/mise/shims:${PATH} \
    DSH_PUBLIC_URL=http://127.0.0.1:3080/ \
    TSX_TSCONFIG_PATH=/opt/dsh/tsconfig.json
WORKDIR /workspace
EXPOSE 3080
# `dsh web` requires a concrete address. Use the container address by default,
# which receives forwarded requests from Podman.
# DSH_PUBLIC_URL is the URL the host browser opens and must name the published host port.
ENTRYPOINT ["/bin/sh", "-c", "exec node --import /opt/dsh/node_modules/tsx/dist/esm/index.mjs /opt/dsh/apps/cli/src/bin.ts web --no-open --host \"${DSH_BIND_HOST:-$(hostname -i | cut -d ' ' -f 1)}\" --port 3080 --public-url \"$DSH_PUBLIC_URL\" \"$@\"", "dsh"]
