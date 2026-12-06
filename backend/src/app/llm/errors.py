"""The LLMError hierarchy (docs/backend.md §6.2). Each error carries the learner message from
architecture.md §5 (LLM status) and the status it puts the learner in."""

from app.domain.enums import CallOutcome, LLMStatus

HINTS: dict[LLMStatus, str] = {
    LLMStatus.CONNECTED: "",
    LLMStatus.NO_KEY: "Add your API key in the settings.",
    LLMStatus.KEY_INVALID: "Your API key was rejected. Check it in the settings.",
    LLMStatus.QUOTA_EXCEEDED: (
        "Your OpenAI account has no credit left. Add credit or raise the project's limit."
    ),
    LLMStatus.RATE_LIMITED: "The provider is rate-limiting your key. Try again in a minute.",
    LLMStatus.PROVIDER_UNREACHABLE: "The LLM provider can't be reached right now. Try again later.",
}


class LLMError(Exception):
    kind = "llm_error"
    status_code = 503
    # The learner status this error leads to; None = the status doesn't change.
    status: LLMStatus | None = None
    outcome = CallOutcome.ERROR
    retryable = False

    def __init__(self, message: str | None = None) -> None:
        self.message = message or (HINTS[self.status] if self.status else "The LLM call failed.")
        super().__init__(self.message)


class LLMNoKey(LLMError):
    kind = "no_key"
    status_code = 409
    status = LLMStatus.NO_KEY


class LLMKeyInvalid(LLMError):
    kind = "key_invalid"
    status = LLMStatus.KEY_INVALID
    outcome = CallOutcome.KEY_INVALID


class LLMQuotaExceeded(LLMError):
    kind = "quota_exceeded"
    status = LLMStatus.QUOTA_EXCEEDED
    outcome = CallOutcome.QUOTA_EXCEEDED


class LLMRateLimited(LLMError):
    kind = "rate_limited"
    status = LLMStatus.RATE_LIMITED
    outcome = CallOutcome.RATE_LIMITED
    retryable = True


class LLMUnreachable(LLMError):
    kind = "provider_unreachable"
    status = LLMStatus.PROVIDER_UNREACHABLE
    outcome = CallOutcome.UNREACHABLE
    retryable = True


class LLMTimeout(LLMError):
    kind = "timeout"
    status = LLMStatus.PROVIDER_UNREACHABLE
    outcome = CallOutcome.TIMEOUT
    retryable = True

    def __init__(self, message: str | None = None) -> None:
        super().__init__(message or "The LLM took too long to answer. Try again.")


class LLMBadOutput(LLMError):
    """Invalid JSON, a failed Pydantic validation, or an answer cut off by the output limit.
    Not a connection problem: the learner's status stays as it is."""

    kind = "bad_output"
    outcome = CallOutcome.SCHEMA_ERROR

    def __init__(self, message: str | None = None) -> None:
        super().__init__(message or "The model's answer was not usable. Try again.")


class LLMModelUnavailable(LLMError):
    """The model is not in the catalog or not offered by the learner's provider."""

    kind = "model_unavailable"
    status_code = 422

    def __init__(self, model: str) -> None:
        super().__init__(f"The model {model} is not available with your API key.")
