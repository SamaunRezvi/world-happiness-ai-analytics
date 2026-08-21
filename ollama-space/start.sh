#!/bin/sh
# Starts the Ollama server, then pulls the model on first boot if it isn't
# already present. Pulling here (container start) instead of in the
# Dockerfile (image build) is a deliberate tradeoff for the free CPU tier's
# limited disk: the built image stays small since it never bundles the
# ~4-5GB model, at the cost of a slow first request after every cold
# start/restart while the model downloads again (Spaces on the free tier
# don't guarantee persistent disk across restarts, so this download can
# repeat -- see README.md).
set -e

ollama serve &
SERVER_PID=$!

# Wait for the server to accept requests before trying to pull.
until ollama list >/dev/null 2>&1; do
  sleep 1
done

if ! ollama list | grep -q "$MODEL_NAME"; then
  echo "Pulling $MODEL_NAME (first boot only -- this can take several minutes on the free tier)..."
  ollama pull "$MODEL_NAME"
fi

wait "$SERVER_PID"
