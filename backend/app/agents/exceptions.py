"""Exceptions raised by the AI layer.

All subclass OllamaError so routes can register one fallback handler while
still special-casing the specific failure modes that need a different HTTP
status (unavailable vs. timeout vs. model missing vs. bad output).
"""


class OllamaError(Exception):
    """Base class for all Ollama/AI-layer errors."""


class OllamaUnavailableError(OllamaError):
    """The Ollama service could not be reached at all."""


class OllamaTimeoutError(OllamaError):
    """Ollama did not respond within the configured timeout."""


class OllamaModelNotFoundError(OllamaError):
    """The configured model is not pulled/available on the Ollama server."""


class OllamaInvalidResponseError(OllamaError):
    """Ollama responded, but its output was not valid JSON."""


class AIOutputValidationError(OllamaError):
    """Ollama returned valid JSON, but it didn't match the expected schema."""
