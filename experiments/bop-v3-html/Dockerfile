# Optional local comparison against a freshly built copy of the current application image.
ARG BASE=oge-current
FROM node:24.15.0-bookworm-slim AS node
FROM ${BASE}
USER root
COPY --from=node /usr/local/bin/node /usr/local/bin/node
COPY --from=node /usr/local/lib/node_modules/npm /usr/local/lib/node_modules/npm
ENV PLAYWRIGHT_BROWSERS_PATH=/ms-playwright
WORKDIR /work
COPY experiments/bop-v3-html/package*.json ./
RUN node /usr/local/lib/node_modules/npm/bin/npm-cli.js ci --omit=dev +    && node node_modules/playwright-core/cli.js install --with-deps --only-shell chromium +    && rm -rf /root/.npm /var/lib/apt/lists/*
COPY experiments/bop-v3-html/*.mjs ./
USER 10001:10001
ENTRYPOINT ["node", "/work/render.mjs", "/input", "/output"]
