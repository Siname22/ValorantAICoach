"""Shared write-ahead continuity check. Caller holds the domain row lock."""

import os


def write_witness(file, digest: bytes) -> None:
    file.seek(0)
    if len(digest) != 64 or file.write(digest) != 64:
        raise OSError("Incomplete quota witness")
    os.fsync(file.fileno())
