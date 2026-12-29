FROM ghcr.io/ggml-org/llama.cpp:server
COPY gemma.gguf /models/
COPY gemma-goz.gguf /models/
EXPOSE 8080
CMD ["-m", "/models/gemma.gguf", "--mmproj", "/models/gemma-goz.gguf", "--host", "0.0.0.0", "--port", "8080", "-c", "8192", "-np", "1", "-t", "2", "--cache-ram", "0", "--jinja", "--chat-template-kwargs", "{\"enable_thinking\":false}", "--temp", "0.6"]
