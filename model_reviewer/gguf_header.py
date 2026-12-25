"""Reads the text values of a GGUF header without loading the model. Standard library only.

The file comes from the Internet, so the sizes it declares are not trusted: an oversized text or a truncated header is
an error, never a memory allocation."""
from __future__ import annotations

import struct

SIZES = {0: 1, 1: 1, 2: 2, 3: 2, 4: 4, 5: 4, 6: 4, 7: 1, 10: 8, 11: 8, 12: 8}  # Bytes of each plain type.
TEXT, LIST = 8, 9
MAX_TEXT = 4 * 1024 * 1024
MAX_KEYS = 100_000
MAX_STEP = 1 << 48


class Unreadable(ValueError):
    """The model cannot be read. The argument is a key of texts.py."""


def texts(path) -> dict[str, str]:
    """The text values of the header. Lists (the vocabulary) are skipped."""
    with open(path, "rb") as source:
        def number(kind: str) -> int:
            size = struct.calcsize("<" + kind)
            raw = source.read(size)
            if len(raw) != size:
                raise Unreadable("header_truncated")
            return struct.unpack("<" + kind, raw)[0]

        def text() -> str:
            size = number("Q")
            raw = source.read(size) if size <= MAX_TEXT else b""
            if len(raw) != size:
                raise Unreadable("header_size")
            return raw.decode("utf-8", "replace")

        def jump(size: int) -> None:
            if size > MAX_STEP:
                raise Unreadable("header_size")
            source.seek(size, 1)

        def skip(kind: int, depth: int = 0) -> None:
            if kind in SIZES:
                jump(SIZES[kind])
            elif kind == TEXT:
                jump(number("Q"))
            elif kind == LIST and depth < 4:
                inner, count = number("I"), number("Q")
                if inner in SIZES:
                    jump(SIZES[inner] * count)
                else:
                    for _ in range(count):  # Ends at the end of the file at the latest: number() fails there.
                        skip(inner, depth + 1)
            else:
                raise Unreadable("header_type")

        if source.read(4) != b"GGUF":
            raise Unreadable("not_gguf")
        version, _tensors, count = number("I"), number("Q"), number("Q")
        if version not in (2, 3) or count > MAX_KEYS:
            raise Unreadable("header_version")
        values = {}
        for _ in range(count):
            key, kind = text(), number("I")
            if kind == TEXT:
                values[key] = text()
            else:
                skip(kind)
        return values


def templates(values: dict[str, str]) -> dict[str, str]:
    """The chat templates of a header: the usual one and, if any, those for other uses (tools, for example)."""
    prefix = "tokenizer.chat_template"
    return {key[len(prefix):].lstrip("."): value for key, value in values.items()
            if key == prefix or key.startswith(prefix + ".")}


def is_chat_model(values: dict[str, str]) -> bool:
    """A GGUF without a vocabulary is a part of another model (its vision, a shard): it does not chat."""
    return any(key.startswith("tokenizer.") for key in values)
