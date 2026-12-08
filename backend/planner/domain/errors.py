"""Domain errors. No framework types."""


class ValidationError(Exception):
    """The caller asked for something the domain refuses to score."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message
