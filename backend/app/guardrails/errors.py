class GuardrailViolation(Exception):
    """Raised when a guardrail blocks an input, tool call or action.

    `code` is a stable machine-readable string the frontend can switch on.
    """

    def __init__(self, code: str, message: str, retry_after: int | None = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.retry_after = retry_after   # seconds the client should wait before retrying, when known
