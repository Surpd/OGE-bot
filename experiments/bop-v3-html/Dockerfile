# Build the root Dockerfile as oge-current before building this experiment.
ARG BASE=oge-current
FROM node:24.15.0-bookworm-slim AS node
FROM ${BASE}
USER root
COPY --from=node /usr/local/bin/node /usr/local/bin/node
COPY --from=node /usr/local/lib/node_modules/npm /usr/local/lib/node_modules/npm
ENV PLAYWRIGHT_BROWSERS_PATH=/ms-playwright
COPY experiments/bop-v3-html/package*.json /opt/bop/
ARG BROWSER=chromium
ARG BROWSER_OPTIONS=--only-shell
RUN --mount=type=secret,id=proxy_ca \
    if [ -f /run/secrets/proxy_ca ]; then export NODE_EXTRA_CA_CERTS=/run/secrets/proxy_ca; fi \
    && cd /opt/bop \
    && node /usr/local/lib/node_modules/npm/bin/npm-cli.js ci --omit=dev \
    && node node_modules/playwright-core/cli.js install --with-deps ${BROWSER_OPTIONS} "${BROWSER}" \
    && groupadd --gid 10001 bop \
    && useradd --uid 10001 --gid 10001 --create-home bop \
    && chmod -R a+rX /ms-playwright \
    && rm -rf /root/.npm /var/lib/apt/lists/*
COPY experiments/bop-v3-html/*.mjs experiments/bop-v3-html/*.py experiments/bop-v3-html/layout.cjs experiments/bop-v3-html/cards.css ./experiments/bop-v3-html/
COPY experiments/bop-v3-html/fonts ./experiments/bop-v3-html/fonts
RUN chmod -R a+rX experiments \
    && ln -s /opt/bop/node_modules experiments/bop-v3-html/node_modules \
    && PYTHONPATH=. .venv/bin/python experiments/bop-v3-html/assets.py /opt/bop/assets \
    && chmod -R a+rX /opt/bop/assets
USER 10001:10001
