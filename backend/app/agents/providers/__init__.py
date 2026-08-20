"""Contextual-answer providers: pluggable backends QuestionAnswerer can
draft an LLM-grounded answer from once every deterministic option
(database, knowledge base, Answer Bank, knockout evaluation) is
exhausted. See base.py for the shared interface, ollama_provider.py for
the local-Ollama implementation, and chatgpt_browser_provider.py for the
ChatGPT-via-dedicated-browser implementation.
"""
