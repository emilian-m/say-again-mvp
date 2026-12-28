FROM python:3.11-slim@sha256:d53230baf257e695b3d3096b8bfe47bb24ebde171eb74b9d3c5164cf017849cf
COPY --from=ghcr.io/astral-sh/uv:0.12.13 /uv /usr/local/bin/uv
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg \
    && rm -rf /var/lib/apt/lists/*
COPY pyproject.toml uv.lock README.md LICENSE THIRD_PARTY_NOTICES.md ./
COPY LICENSES/ LICENSES/
COPY sayagain/ sayagain/
RUN uv lock --check && uv sync --frozen --no-dev --no-editable --extra audio
ARG DEMO_LOCALE=en-US
ENV DEMO_LOCALE=$DEMO_LOCALE
RUN /app/.venv/bin/python -m sayagain.voices "$DEMO_LOCALE"
COPY scenarios/ scenarios/
ARG SOURCE_REVISION=unknown
ENV SOURCE_REVISION=$SOURCE_REVISION
ENV PATH=/app/.venv/bin:$PATH
ENTRYPOINT ["sayagain"]
