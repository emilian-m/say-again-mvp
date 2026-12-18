FROM python:3.11-slim

WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg \
    && rm -rf /var/lib/apt/lists/*
COPY pyproject.toml README.md LICENSE THIRD_PARTY_NOTICES.md ./
COPY LICENSES/ LICENSES/
COPY sayagain/ sayagain/
RUN pip install --no-cache-dir . \
    && python -m piper_tts.download_voices --download-dir /app/voices de_DE-thorsten-medium
COPY scenarios/ scenarios/

ENV PIPER_VOICE=/app/voices/de_DE-thorsten-medium.onnx
ENTRYPOINT ["sayagain"]
