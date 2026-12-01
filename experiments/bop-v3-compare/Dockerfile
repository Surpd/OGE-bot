ARG BASE=oge-current
ARG CHROME=oge-bop-direct
ARG ENGINE=layers

FROM ${BASE} AS native-assets
USER root
RUN apt-get update \
    && apt-get install -y --no-install-recommends librsvg2-2 \
    && rm -rf /var/lib/apt/lists/*
COPY experiments/bop-v3-html/*.py experiments/bop-v3-html/cards.css ./experiments/bop-v3-html/
COPY experiments/bop-v3-html/fonts ./experiments/bop-v3-html/fonts
COPY experiments/bop-v3-compare/*.py ./experiments/bop-v3-compare/
RUN chmod -R a+rX experiments \
    && PYTHONPATH=experiments/bop-v3-compare:experiments/bop-v3-html:. .venv/bin/python -c \
       'from pathlib import Path; from raster import bake_layers; [bake_layers(Path("/opt/bop/layers"), n) for n in (800, 1000)]' \
    && PYTHONPATH=. .venv/bin/python experiments/bop-v3-html/assets.py /opt/bop/assets \
    && chmod -R a+rX /opt/bop/layers /opt/bop/assets

FROM ${BASE} AS runtime-control
FROM ${BASE} AS runtime-pillow
FROM ${BASE} AS runtime-layers
COPY --from=native-assets /opt/bop/layers /opt/bop/layers
COPY --from=native-assets /opt/bop/assets /opt/bop/assets
FROM native-assets AS runtime-svg
FROM ${CHROME} AS runtime-chromium

FROM runtime-${ENGINE}
USER root
COPY experiments/bop-v3-html/*.py experiments/bop-v3-html/cards.css experiments/bop-v3-html/layout.cjs ./experiments/bop-v3-html/
COPY experiments/bop-v3-html/fonts ./experiments/bop-v3-html/fonts
COPY experiments/bop-v3-compare/*.py ./experiments/bop-v3-compare/
COPY scripts/bop_character_gallery.py scripts/bop_v3_pilot.py scripts/bop_v3_html.py ./scripts/
RUN chmod -R a+rX experiments \
    && chmod a+r scripts/bop_character_gallery.py scripts/bop_v3_pilot.py scripts/bop_v3_html.py
ENV PYTHONPATH=/srv/oge-trainer/experiments/bop-v3-compare:/srv/oge-trainer/experiments/bop-v3-html:/srv/oge-trainer
USER 10001:10001
