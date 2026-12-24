class ServiceError(Exception):
    """A rule said no. The API and the MCP server both show `code` and `message` to the caller."""

    def __init__(self, code, message, status=409):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status
