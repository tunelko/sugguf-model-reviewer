"""Finds the models of this computer, or of the given paths, and reads the templates each one brings. It only reads."""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import stat
import struct

from . import gguf_header, settings
from .gguf_header import Unreadable

MAX_JSON = 32 * 1024 * 1024
DIGEST = re.compile(r"sha256[:-]([0-9a-f]{64})")
CHATS = re.compile(r"\bmessages\b|\.(?:Messages|Prompt|System)\b")  # What a chat template uses, and one for web pages does not.
# The orders of a Modelfile that reach the model.
ORDER = re.compile(r'^[ \t]*(SYSTEM|TEMPLATE|MESSAGE)[ \t]+(?:\w+[ \t]+(?="""))?(?:"""(.*?)"""|([^\n]*))', re.IGNORECASE | re.MULTILINE | re.DOTALL)


class Stopped(Exception):
    """The person has closed the program in the middle of a search."""


def is_modelfile(name: str) -> bool:
    """The recipe of an Ollama model: Modelfile, Modelfile.q4 or mine.modelfile."""
    return "modelfile" in (name.lower().split(".")[0], name.lower().rsplit(".", 1)[-1])


def can_be_chosen(path: Path) -> bool:
    """The files that are shown to choose one."""
    return path.suffix.lower() in (".gguf", ".basalt", ".jinja", ".gotmpl") or is_modelfile(path.name)


def files_of(root: Path, stopped) -> list[Path]:
    """The files under a folder, in order. A whole disk can take minutes, so it can be stopped halfway."""
    found = []
    for folder, _folders, names in os.walk(root):
        if stopped():
            raise Stopped
        found += [Path(folder, name) for name in names]
    return sorted(found)


def places() -> tuple[list[Path], list[tuple[str, Path]]]:
    """The folders of Ollama and those of other programs, depending on the system."""
    home = Path.home()
    ollama = [home / ".ollama/models"]
    if os.environ.get("OLLAMA_MODELS"):
        ollama.insert(0, Path(os.environ["OLLAMA_MODELS"]))
    cache = Path(os.environ.get("HF_HOME") or home / ".cache/huggingface")
    loose = [("LM Studio", home / ".lmstudio/models"), ("LM Studio", home / ".cache/lm-studio/models"),
             ("Hugging Face", Path(os.environ.get("HF_HUB_CACHE") or cache / "hub"))]
    if os.name == "nt":
        local = Path(os.environ.get("LOCALAPPDATA") or home / "AppData/Local")
        loose += [("Strata", local / "Strata/Strata-data/models"), ("llama.cpp", local / "llamacpp"), ("llama.cpp", local / "llama.cpp"),
                  ("GPT4All", local / "nomic.ai/GPT4All")]
    else:
        ollama += [Path("/usr/share/ollama/.ollama/models"), Path("/var/lib/ollama/models")]
        loose += [("llama.cpp", home / ".cache/llama.cpp"), ("llama.cpp", home / "Library/Caches/llama.cpp"),
                  ("GPT4All", home / ".local/share/nomic.ai/GPT4All"), ("Basalt", home / "basalt/models"),
                  ("Tintero", home / "tintero/models")]
    return ollama, loose


def template(label: str, text: str, engine: str = "jinja", **more) -> dict:
    return {"label": label, "text": text, "engine": engine, **more}


def model_templates(found: dict[str, str], active: bool = True) -> list[dict]:
    return [template("model", text, variant=name, active=active) for name, text in found.items()]


# --- Ollama -----------------------------------------------------------------------------------------------------------
def is_ollama(folder: Path) -> bool:
    return (folder / "blobs").is_dir() and any((folder / name).is_dir() for name in ("manifests", "manifests-v2"))


def ollama_name(path: str) -> str:
    """The name Ollama shows: registry.ollama.ai/library/deepseek-r1/32b is deepseek-r1:32b."""
    host, *rest, tag = path.split("/")
    known = host in ("registry.ollama.ai", "ollama.com")
    parts = rest[1:] if known and rest[:1] == ["library"] else rest if known else [host, *rest]
    return "/".join(parts) + ":" + tag


def layers_of(data: bytes) -> list[dict]:
    """The parts of a model according to its manifest."""
    try:
        rows = json.loads(data).get("layers") or []
        if all(DIGEST.fullmatch(row["digest"]) and isinstance(row["mediaType"], str) and isinstance(row.get("size", 0), int) for row in rows):
            return rows
    except (ValueError, KeyError, TypeError, AttributeError):
        pass
    raise Unreadable("bad_manifest")


def ollama_part(kind: str, text: str) -> dict:
    """A template, or fixed text: the instructions (system) or the example messages (messages)."""
    return template("ollama", text, "jinja" if "{%" in text else "go") if kind == "template" else template(kind, text, "text")


def modelfile_sources(text: str) -> list[dict]:
    rows = [(kind.lower().replace("message", "messages"), (long or short).strip().strip('"')) for kind, long, short in ORDER.findall(text)]
    return [ollama_part(kind, value) for kind, value in rows if value]


def ollama_sources(folder: Path, layers: list[dict]) -> list[dict]:
    """What an Ollama model brings: its template, its instructions, and the template inside the GGUF."""
    def blob(layer: dict) -> Path:
        return folder / "blobs" / layer["digest"].replace(":", "-")

    sources, own = [], False
    for layer in layers:
        kind = layer["mediaType"].rsplit(".", 1)[-1]
        if kind in ("template", "system", "messages"):
            if blob(layer).stat().st_size > MAX_JSON:
                raise Unreadable("header_size")
            own = own or kind == "template"
            sources.append(ollama_part(kind, blob(layer).read_text("utf-8", "replace")))
    for layer in layers:
        if layer["mediaType"].endswith("image.model"):
            sources += model_templates(gguf_header.templates(gguf_header.texts(blob(layer))), active=not own)
    return sources


def ollama_models(folder: Path, stopped) -> list[dict]:
    """The models of an Ollama folder. It uses two manifest folders at once and a model may be in only one: both are read."""
    rows = {}
    for root in (folder / "manifests", folder / "manifests-v2"):
        for path in files_of(root, stopped):
            if stopped():
                raise Stopped
            name = ollama_name(path.relative_to(root).as_posix())
            entry = {"place": "Ollama", "name": name, "size": None}
            try:
                layers = layers_of(path.read_bytes())
                entry["size"] = sum(row.get("size", 0) for row in layers)
                entry["sources"] = ollama_sources(folder, layers)
            except Unreadable as exc:
                entry["error"] = exc.args[0]
            except FileNotFoundError:
                entry["error"] = "missing_part"
            except OSError:
                entry["error"] = "damaged"
            if "error" not in entry or name not in rows:
                rows[name] = entry
    return list(rows.values())


# --- Everything else --------------------------------------------------------------------------------------------------
def basalt_templates(path: Path) -> dict[str, str]:
    """The template stored in a .basalt: in its own section, or among the values of the GGUF it came from."""
    with open(path, "rb") as source:
        head = source.read(64 << 10)
        try:
            magic, version, count, _size = struct.unpack_from("<8sIIQ", head)
            if magic != b"BASALTMF" or version != 2 or count > 500:
                raise Unreadable("bad_basalt")
            parts = {}
            for index in range(count):
                name, offset, size = struct.unpack_from("<64sQQ", head, 64 + index * 128)
                parts[name.rstrip(b"\0").decode("utf-8", "replace")] = offset, size
        except struct.error:
            raise Unreadable("bad_basalt") from None

        def read(name: str) -> bytes:
            offset, size = parts[name]
            if size > MAX_JSON or offset > gguf_header.MAX_STEP:
                raise Unreadable("header_size")
            source.seek(offset)
            return source.read(size)

        if "tokenizer/chat_template.jinja" in parts:
            return {"": read("tokenizer/chat_template.jinja").decode("utf-8", "replace")}
        values = json.loads(read("meta")).get("gguf_kv") or {} if "meta" in parts else {}
        return gguf_header.templates({key: value for key, value in values.items() if isinstance(value, str)})


def folder_templates(folder: Path) -> dict[str, str]:
    """The template of a model in Hugging Face format, which keeps it loose or inside a JSON."""
    found = {path.stem.replace("chat_template", ""): path.read_text("utf-8", "replace")
             for path in [*folder.glob("chat_template*.jinja"), *folder.glob("additional_chat_templates/*.jinja")]
             if path.stat().st_size <= MAX_JSON}
    for name in ("chat_template.json", "processor_config.json", "tokenizer_config.json"):
        path = folder / name
        if path.is_file() and path.stat().st_size <= MAX_JSON:
            value = json.loads(path.read_text("utf-8", "replace"))
            value = value.get("chat_template") if isinstance(value, dict) else None
            if isinstance(value, str):
                rows = {"": value}
            else:
                rows = {str(row.get("name")): row.get("template") for row in value or () if isinstance(row, dict)} if isinstance(value, list) else {}
            for key, text in rows.items():
                if isinstance(text, str) and text not in found.values():
                    found[f"{key} {name}".strip() if key in found else key] = text
    return found


def of_a_folder(path: Path) -> bool:
    """Whether folder_templates() already reads this template with the rest of its model."""
    folder = path.parent.parent if path.parent.name == "additional_chat_templates" else path.parent
    return (folder != path.parent or path.name.startswith("chat_template")) and any(
        (folder / name).is_file() for name in ("tokenizer_config.json", "chat_template.jinja"))


def folder_name(folder: Path) -> str:
    """The name of the model of a folder. The Hugging Face cache stores it as models--author--model."""
    cached = next((part for part in folder.parts if part.startswith("models--")), None)
    if cached:
        return cached[8:].replace("--", "/")
    return f"{folder.parent.name}/{folder.name}" if folder.name.startswith("tokenizer") else folder.name


def loose_models(place: str, root: Path, stopped) -> list[dict]:
    """The models of a folder, or that of a file: GGUF, Basalt, Hugging Face format, a Modelfile or a loose template."""
    found, folders = [], set()
    for path in files_of(root, stopped) if root.is_dir() else [root]:
        if stopped():
            raise Stopped
        kind, single = path.suffix.lower(), path == root
        in_folder = path.name in ("tokenizer_config.json", "chat_template.jinja") and not (single and kind == ".jinja")
        recipe = is_modelfile(path.name)  # Loose templates are only looked for where the person says: programs carry many of their own.
        loose = not place and kind in (".jinja", ".gotmpl") and not of_a_folder(path)
        if not (kind in (".gguf", ".basalt") or in_folder or recipe or loose or single) or not path.is_file():
            continue
        entry = {"place": place, "name": path.stem, "size": path.stat().st_size, "path": str(path)}
        try:
            if kind == ".gguf":
                values = gguf_header.texts(path)
                if not gguf_header.is_chat_model(values):
                    continue  # A part of another model, such as its vision: it does not chat.
                entry["sources"] = model_templates(gguf_header.templates(values))
            elif kind == ".basalt":
                entry["sources"] = model_templates(basalt_templates(path))
            elif in_folder:
                if path.parent in folders:
                    continue
                folders.add(path.parent)
                entry.update(name=folder_name(path.parent), size=None, path=str(path.parent))
                entry["sources"] = model_templates(folder_templates(path.parent))
                if not entry["sources"] and not single:
                    continue  # A model that does not chat, such as those that search for similar texts.
            elif recipe or kind in (".jinja", ".gotmpl", ".txt"):
                if entry["size"] > MAX_JSON:
                    raise Unreadable("header_size")
                text = path.read_text("utf-8", "replace")
                if recipe:
                    entry.update(name=f"{path.parent.name}/{path.name}", sources=modelfile_sources(text))
                    if not entry["sources"] and not single:
                        continue  # It only says which model it starts from.
                elif loose and not single and not CHATS.search(text):
                    continue
                else:
                    entry["sources"] = [template("file", text, "go" if "{%" not in text and "{{ ." in text else "jinja")]
            else:
                raise Unreadable("unknown_file")
        except Unreadable as exc:
            entry["error"] = exc.args[0]
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            entry["error"] = "damaged"
        found.append(entry)
    return found


def searched(paths: list[str], computer: bool) -> list[tuple[str, Path, bool]]:
    """Where it looks: the given paths and, with `computer`, the folders the person has added and the usual ones.
    Each with the program it belongs to and whether somebody has asked for it, and so should be there."""
    places_ = [("", Path(path).expanduser(), True) for path in dict.fromkeys([*paths, *(settings.folders() if computer else ())])]
    if computer:
        ollama, loose = places()
        places_ += [("Ollama", folder, False) for folder in ollama] + [(place, folder, False) for place, folder in loose]
    return places_


def find(paths: list[str], computer: bool, stopped=lambda: False) -> tuple[list[dict], list[dict]]:
    """The models of the given paths and, with `computer`, those of this computer. Also what could not be looked at,
    as texts.py keys with their values. Each model says in "root" which path it was found through."""
    found, problems, folders, seen = [], [], set(), set()
    for place, folder, asked in searched(paths, computer):
        try:
            real = folder.resolve()
            if real in folders:
                continue
            folders.add(real)
            if stat.S_ISDIR(folder.stat().st_mode):
                os.scandir(folder).close()  # Without permission it fails here, instead of looking empty.
            rows = ollama_models(folder, stopped) if place == "Ollama" or is_ollama(folder) else loose_models(place, folder, stopped)
        except FileNotFoundError:
            if asked:
                problems.append({"key": "missing", "path": str(folder)})
            continue
        except PermissionError:
            problems.append({"key": "no_permission", "folder": str(folder)})
            continue
        except OSError as exc:
            problems.append({"key": "unreadable_folder", "folder": str(folder), "error": exc.strerror or type(exc).__name__})
            continue
        if asked and not rows:
            problems.append({"key": "empty", "path": str(folder)})
        for row in rows:
            if row.get("path") is None or row["path"] not in seen:
                seen.add(row.get("path"))
                found.append({**row, "root": str(folder)})
    return found, problems
