"""One error type for every business-rule failure, so the API answers consistently:
{"error": {"code": "...", "message": "...", ...extra}}"""


class AppError(Exception):
    def __init__(self, status: int, code: str, message: str, **extra):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message
        self.extra = extra

    def body(self) -> dict:
        return {"error": {"code": self.code, "message": self.message, **self.extra}}


def not_found(what: str = "Item") -> AppError:
    return AppError(404, "not_found", f"{what} not found")


def forbidden(message: str = "You are not allowed to do that") -> AppError:
    return AppError(403, "forbidden", message)


def unauthorized(message: str = "Please log in") -> AppError:
    return AppError(401, "unauthorized", message)
