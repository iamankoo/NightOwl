# Ollama-backed AI agents: job description analysis, resume matching.
#
#   clients/   OllamaClient - the only code that talks HTTP to Ollama
#   schemas/   Pydantic models for LLM-facing and API-facing structured data
#   services/  JobAnalyzer, ResumeMatcher - orchestrate client + prompts + schemas
#   prompts/   prompt templates, kept out of Python source
#
# Route handlers never call OllamaClient directly - they depend on the
# services above, which are independently testable via a mocked transport.
