---
title: World Happiness Ollama
emoji: 🌍
colorFrom: blue
colorTo: indigo
sdk: docker
app_port: 7860
pinned: false
---

Ollama server for the World Happiness Analytics backend. Exposes the
standard Ollama HTTP API on port 7860 so the Flask backend (deployed
separately on Render) can send it generation requests.

## What runs here

`qwen2.5-coder:7b`, the code-generation model the backend's AI Assistant
calls to turn natural-language questions into pandas code.

## Free-tier tradeoff

The model is pulled on first container start, not baked into the image at
build time. That keeps the image itself small (a few hundred MB instead of
several GB), which matters on the free CPU tier's limited disk, but it means
the first request after any cold start or restart is slow while the model
downloads again, since the free tier doesn't guarantee persistent disk
across restarts. Everything after that first pull is normal Ollama
inference speed for the hardware.

## Connecting the backend

Once this Space is running, copy its public URL (Settings tab, or the URL
this page loads at) and set it as `OLLAMA_HOST` in the backend's
environment on Render, for example:

```
OLLAMA_HOST=https://<your-username>-<space-name>.hf.space
```
