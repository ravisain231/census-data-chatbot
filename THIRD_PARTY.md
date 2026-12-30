# Credits

Earlier versions of this project adapted the conversation flow from [Streamlit's chatbot template](https://github.com/streamlit/chatbot-template) under [Apache 2.0](licenses/Streamlit.txt) and the tool loop and workspace from Nick Blokhin's [Green-Agent](https://github.com/w512/Green-Agent) under [MIT](licenses/Green-Agent.txt). This version replaces the old agent loop and implements the Streamlit client around a typed FastAPI response. The notices are retained for attribution.

Docker downloads [llama.cpp b13810](https://github.com/ggml-org/llama.cpp/releases/tag/b13810) under [MIT](licenses/llama.cpp.txt) and the [Qwen3-0.6B](https://huggingface.co/Qwen/Qwen3-0.6B) weights from the [Ollama registry](https://ollama.com/library/qwen3:0.6b) under [Apache 2.0](https://huggingface.co/Qwen/Qwen3-0.6B/blob/main/LICENSE). The binaries and weights are outside the repository. The Python packages, including [Monty](https://github.com/pydantic/monty), are installed from PyPI.

The [Census sources](sources/README.md) and their derived indexes are included for private assessment. The software licenses above do not cover the reports.
