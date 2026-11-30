"""One error type for everything the package refuses.

SPFError subclasses SystemExit, so the CLI behaves as it always did: an uncaught one prints
its message and exits 1. Code that embeds the package (a server) catches it and branches on
`reason` instead of parsing the message. (Not `code`: SystemExit.code is what Python prints.)
"""


class SPFError(SystemExit):
    def __init__(self, message, reason="error"):
        super().__init__(message)
        self.message = message
        self.reason = reason

    def __str__(self):
        return self.message
