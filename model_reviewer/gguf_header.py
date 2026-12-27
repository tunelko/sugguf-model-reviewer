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
KEPT = ("tokenizer.ggml.tokens", "tokenizer.ggml.merges")  # The lists that are read: the vocabulary.
MAX_LIST = 128 * 1024 * 1024


class Unreadable(ValueError):
    """The model cannot be read. The argument is a key of texts.py."""


def texts(path) -> dict:
    """The text values of the header and, as bytes joined by a zero, the lists of the vocabulary. The rest is skipped."""
    with open(path, "rb", buffering=1 << 20) as source:
        def number(kind: str) -> int:
            size = struct.calcsize("<" + kind)
            raw = source.read(size)
            if len(raw) != size:
                raise Unreadable("header_truncated")
            return struct.unpack("<" + kind, raw)[0]

        def data() -> bytes:
            size = number("Q")
            raw = source.read(size) if size <= MAX_TEXT else b""
            if len(raw) != size:
                raise Unreadable("header_size")
            return raw

        def text() -> str:
            return data().decode("utf-8", "replace")

        def joined(count: int) -> bytes:
            rows, size = [], 0
            for _ in range(count):
                rows.append(data())
                size += len(rows[-1]) + 1
                if size > MAX_LIST:
                    raise Unreadable("header_size")
            return b"\0".join(rows)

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
            elif kind == LIST and key in KEPT:
                inner, size = number("I"), number("Q")
                if inner != TEXT:
                    raise Unreadable("header_type")
                values[key] = joined(size)
            else:
                skip(kind)
        return values


def templates(values: dict[str, str]) -> dict[str, str]:
    """The chat templates of a header: the usual one and, if any, those for other uses (tools, for example)."""
    prefix = "tokenizer.chat_template"
    return {key[len(prefix):].lstrip("."): value for key, value in values.items()
            if key == prefix or key.startswith(prefix + ".")}


def companion(values: dict[str, str]) -> str:
    """What a GGUF that does not chat is for the models beside it: an adapter, their vision or, if empty, something else."""
    kind = values.get("general.type")
    return "adapter" if kind == "adapter" else "vision" if kind == "mmproj" or values.get("general.architecture") == "clip" else ""


def is_chat_model(values: dict[str, str]) -> bool:
    """A GGUF without a vocabulary is a part of another model (its vision, a shard): it does not chat."""
    return any(key.startswith("tokenizer.") for key in values)
