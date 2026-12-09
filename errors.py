"""Shared failure contract; no dependency on protocol or runtime implementation.

@req REQ-04 @req REQ-14 @req REQ-18
"""


class TransferError(ValueError):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code
