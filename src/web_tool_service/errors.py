"""What a client gets when something goes wrong."""


class ToolError(Exception):
    """An error with a code. `message` is for the model, and `detail` only for the user.
    Neither has text by a stranger."""

    def __init__(self, status: int, code: str, message: str, detail: str | None = None):
        super().__init__(code)
        self.status = status
        self.code = code
        self.message = message
        self.detail = detail

    def as_json(self) -> dict:
        error = {"code": self.code, "message": self.message}
        if self.detail:
            error["detail"] = self.detail
        return {"error": error}
