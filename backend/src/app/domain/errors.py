"""Domain errors (docs/backend.md §5, §6.7). The API maps them to `{"error": {kind, message}}`
with the status code each class carries."""


class DomainError(Exception):
    status_code = 400
    kind = "bad_request"

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class NotFound(DomainError):
    """Missing, or another learner's object (B10: 404, never 403)."""

    status_code = 404
    kind = "not_found"

    def __init__(self, what: str = "Not found.") -> None:
        super().__init__(what)


class Conflict(DomainError):
    status_code = 409
    kind = "conflict"


class InvalidState(Conflict):
    """An illegal status transition or an action not allowed in the current state."""

    kind = "invalid_state"


class NotAuthenticated(DomainError):
    status_code = 401
    kind = "not_authenticated"

    def __init__(self, message: str = "Please log in.") -> None:
        super().__init__(message)


class Invalid(DomainError):
    """A request that is well-formed but not acceptable (e.g. a model the key can't use)."""

    status_code = 422
    kind = "invalid"


class Throttled(DomainError):
    status_code = 429
    kind = "throttled"


class NeedsClarification(DomainError):
    """Stage 0 said `vague` or `not_math` (explanation-pipeline.md §2): 422, nothing stored."""

    status_code = 422
    kind = "needs_clarification"

    def __init__(self, question: str, suggestions: list[str]) -> None:
        super().__init__(question)
        self.question = question
        self.suggestions = suggestions


EXPLANATION_FIRST = "Read the explanation first."


class JobFailed(Exception):
    """A pipeline gave up (e.g. the checks failed twice). `message` is shown to the learner and
    stored on the job (backend.md B1)."""

    def __init__(self, kind: str, message: str) -> None:
        super().__init__(message)
        self.kind = kind
        self.message = message
