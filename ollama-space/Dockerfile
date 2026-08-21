# Ollama server for the World Happiness Analytics backend, packaged as a
# Hugging Face Space (Docker SDK). See README.md in this folder for the
# required Space configuration and the disk/RAM tradeoff this Dockerfile
# makes on purpose.
FROM ollama/ollama:latest

# Hugging Face Spaces' Docker SDK requires the app to listen on port 7860
# (see app_port in README.md). OLLAMA_HOST controls what address/port the
# Ollama server itself binds to, so this is Ollama's own env var, not the
# backend's -- point the backend's OLLAMA_HOST at this Space's public URL
# separately (see the root .env.example).
ENV OLLAMA_HOST=0.0.0.0:7860
EXPOSE 7860

# The model the backend expects (must match OLLAMA_MODEL in backend/.env).
# Deliberately NOT pulled here at build time -- see start.sh and README.md
# for why: it's pulled on first container start instead, so the image
# itself stays small and quick to build/push.
ENV MODEL_NAME=qwen2.5-coder:7b

COPY start.sh /start.sh
RUN chmod +x /start.sh

ENTRYPOINT ["/start.sh"]
