"""Finds on Hugging Face the official template and vocabulary of the models that this program brings no reference for.

It goes from a model to the one it was made from until it reaches a repository of a known maker. Only those count as
official: anybody can write in a file that it comes from a repository of their own. It needs no account. It downloads
the template and the vocabulary, never the weights, and keeps them for the next time."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import gzip
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

from . import NAME, __version__, inventory, settings, vocabulary
from .known import MAKERS

SITE = "https://huggingface.co"
REPOSITORY = re.compile(r"[\w-][\w.-]*/[\w-][\w.-]*")
MIRROR = "unsloth"  # Publishes, for everybody, the models whose makers ask for an account. It counts as a known variant.
WANTED = ("chat_template.jinja", "chat_template.json", "tokenizer_config.json", "tokenizer.json", "vocab.json", "merges.txt", "tiktoken.model")
WEEK, DAY = 7 * 86400, 86400
MAX_STEPS = 5
PART = 256 << 10  # What is downloaded at a time: between one and the next it can be stopped.


class Missing(Exception):
    """The repository does not exist, or asks for an account."""


class NoConnection(Exception):
    """Hugging Face does not answer."""


def fetch(path: str, limit: int = 4 << 20, stopped=lambda: False) -> bytes:
    request, data = urllib.request.Request(SITE + path, headers={"User-Agent": f"{NAME.lower()}/{__version__}"}), bytearray()
    try:
        if stopped():
            raise inventory.Stopped
        with urllib.request.urlopen(request, timeout=15) as answer:
            while len(data) <= limit and (part := answer.read(min(PART, limit + 1 - len(data)))):
                data += part
                if stopped():
                    raise inventory.Stopped
            if len(data) <= limit and answer.length:  # What was left to come. Half a template would look like a changed one.
                raise NoConnection(path)
    except urllib.error.HTTPError as exc:
        raise (Missing if exc.code in (401, 403, 404, 451) else NoConnection)(path) from None
    except (OSError, ValueError, http.client.HTTPException) as exc:
        raise NoConnection(str(exc)) from None
    if len(data) > limit:
        raise Missing(path)
    return bytes(data)


class Hub:
    def __init__(self, stopped=lambda: False):
        self.stopped, self.down = stopped, False
        self.locks, self.guard, self.done = {}, threading.Lock(), {}
        self.folder = settings.file().parent / "official"

    # --- What it already knows ----------------------------------------------------------------------------------------
    def once(self, key: str, make):
        """The answer to a question, asked only once although several models need it, and remembered for some days."""
        with self.guard:
            lock = self.locks.setdefault(key, threading.Lock())
        with lock:
            if key not in self.done:
                self.done[key] = self.remembered(key, make)
            return self.done[key]

    def remembered(self, key: str, make):
        path, old = self.folder / (hashlib.sha256(key.encode()).hexdigest()[:32] + ".json.gz"), None
        try:
            old = json.loads(gzip.decompress(path.read_bytes()))
            if old["key"] == key and 0 <= time.time() - old["when"] < (WEEK if old["value"] else DAY):
                return old["value"]
        except (OSError, ValueError, KeyError, TypeError, EOFError):
            old = None
        if self.stopped():
            raise inventory.Stopped
        try:
            if self.down:
                raise NoConnection
            value = make()
        except Missing:
            value = None
        except NoConnection:
            self.down = True
            if old:
                return old["value"]  # Better one of some days ago than none.
            raise
        try:
            self.folder.mkdir(parents=True, exist_ok=True)
            new = path.with_suffix(f".{os.getpid()}.new")
            new.write_bytes(gzip.compress(json.dumps({"key": key, "when": time.time(), "value": value}).encode()))
            os.replace(new, path)
        except OSError:
            pass  # Without permission to write it is asked again the next time.
        return value

    # --- Repositories -------------------------------------------------------------------------------------------------
    def about(self, repository: str) -> dict | None:
        """The version of a repository, what it was made from and its files."""
        def ask() -> dict:
            row = json.loads(fetch(f"/api/models/{repository}", stopped=self.stopped))
            base = (row.get("cardData") or {}).get("base_model") or []
            files = {}
            for name in sorted((file["rfilename"] for file in row.get("siblings") or ()), key=lambda name: (name.count("/"), name)):
                if name.count("/") < 2 and name.rsplit("/", 1)[-1] in WANTED:
                    files.setdefault(name.rsplit("/", 1)[-1], name)  # The one closest to the root.
            return {"id": row["id"], "version": row["sha"], "date": (row.get("lastModified") or "")[:10], "account": bool(row.get("gated")),
                    "base": [name for name in ([base] if isinstance(base, str) else base) if isinstance(name, str)], "files": files}
        return self.once("about " + repository, ask) if REPOSITORY.fullmatch(repository) and ".." not in repository else None

    def maker_of(self, repository: str) -> tuple[dict | None, str]:
        """The repository of a known maker that a model comes from. If there is none, the last one that was found."""
        last = repository
        for _ in range(MAX_STEPS):
            about = self.about(repository)
            if not about:
                break
            last = about["id"]
            if last.split("/")[0].lower() in MAKERS and about["files"]:
                return about, last
            if not about["base"]:
                break
            repository = about["base"][0]
        return None, last

    def search(self, words: str) -> list[str]:
        """The repositories of known makers with that name. For the models of the Ollama library, which do not say where they come from."""
        def ask() -> list[str]:
            query = urllib.parse.urlencode({"search": words, "sort": "downloads", "limit": 100})
            return [row["id"] for row in json.loads(fetch("/api/models?" + query, stopped=self.stopped))]
        return [name for name in self.once("search " + words, ask) or () if name.split("/")[0].lower() in MAKERS][:3]

    def reference(self, about: dict) -> dict | None:
        """The template and the vocabulary of a repository. If it asks for an account, those of its public copy."""
        def ask() -> dict:
            files = about["files"]
            names = [name for name in files if not (name in ("vocab.json", "merges.txt", "tiktoken.model") and "tokenizer.json" in files)]
            with tempfile.TemporaryDirectory() as temporary:
                folder = Path(temporary)
                with ThreadPoolExecutor(max_workers=4) as pool:
                    parts = pool.map(lambda name: fetch(f"/{about['id']}/resolve/{about['version']}/{files[name]}", vocabulary.MAX_FILE, self.stopped), names)
                    for name, data in zip(names, parts):
                        (folder / name).write_bytes(data)
                try:
                    templates, table = inventory.folder_templates(folder), vocabulary.of_folder(folder)
                except (ValueError, KeyError, TypeError, AttributeError):
                    raise Missing(about["id"]) from None

            def address(name: str) -> str:
                return f"{SITE}/{about['id']}/resolve/{about['version']}/{files[name]}"
            return {"templates": {variant: {"text": text, "source": address(file)} for variant, (text, file) in templates.items()},
                    "tokens": table["tokens"].decode("utf-8", "replace") if table else "", "merges": table["merges"] if table else None,
                    "table_source": address(Path(table["origin"]).name) if table else ""}
        found = None if about["account"] else self.once(f"references {about['id']} {about['version']}", ask)
        if found:
            maker = about["id"].split("/")[0]
            return {**found, "id": about["id"], "publisher": maker if maker != MIRROR else "Unsloth", "family": about["id"].split("/")[1],
                    "date": about["date"], "official": maker != MIRROR}
        copy = self.about(f"{MIRROR}/{about['id'].split('/')[1]}") if not about["id"].startswith(MIRROR + "/") else None
        return self.reference(copy) if copy and copy["files"] else None

    # --- Models -------------------------------------------------------------------------------------------------------
    def lookup(self, entry: dict) -> tuple[list[dict], dict | None]:
        """The references for a model and, if there are none, why: a code of texts.py and the repository. A repository may
        have only the vocabulary, or only the template: then it goes on with the next one."""
        rows, note = [], {"code": "maker", "name": next(iter(entry.get("repositories") or entry.get("search") or ()), "")}

        def complete() -> bool:
            return any(row["templates"] for row in rows) and any(row["tokens"] for row in rows)

        try:
            for repository in entry.get("repositories") or ():
                if complete():
                    break
                about, last = self.maker_of(repository)
                note = {"code": "account" if about else "maker", "name": last}
                if about and (found := self.reference(about)):
                    rows.append({**found, "guess": False})
            for words in entry.get("search") or ():
                if complete():
                    break
                rows += [{**found, "guess": True} for name in self.search(words)
                         if (about := self.about(name)) and about["files"] and (found := self.reference(about))]
        except NoConnection:
            return rows, {"code": "connection", "name": ""}
        except (ValueError, KeyError, TypeError, AttributeError):  # An answer that makes no sense.
            pass
        return rows, None if rows else note
