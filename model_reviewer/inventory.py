"""Finds the models of this computer, or of the given paths, and reads the templates each one brings. It only reads."""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import shutil
import stat
import struct
import subprocess

from . import gguf_header, known, settings, vocabulary
from .gguf_header import Unreadable

MAX_JSON = 32 * 1024 * 1024
DIGEST = re.compile(r"sha256[:-]([0-9a-f]{64})")
CHATS = re.compile(r"\bmessages\b|\.(?:Messages|Prompt|System)\b")  # What a chat template uses, and one for web pages does not.
SERVED = ("usr/share/ollama/.ollama/models", "var/lib/ollama/models")  # Where Ollama keeps them as a service of Linux.
UNSEEN = ("weights", "vocabulary")  # What every model has and is not reviewed.
PICKLES = (".bin", ".pt", ".pth", ".pkl", ".pickle", ".ckpt")
# The orders of a Modelfile that reach the model.
ORDER = re.compile(r'^[ \t]*(SYSTEM|TEMPLATE|MESSAGE|ADAPTER)[ \t]+(?:\w+[ \t]+(?="""))?(?:"""(.*?)"""|([^\n]*))', re.IGNORECASE | re.MULTILINE | re.DOTALL)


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


def distributions() -> tuple[list[str], list[str]]:
    """The Linux systems inside Windows (WSL): those that are running and those that are stopped, which are not started."""
    def names(*options: str) -> list[str]:
        try:
            done = subprocess.run(["wsl.exe", "--list", "--quiet", *options], capture_output=True, stdin=subprocess.DEVNULL, timeout=10,
                                  creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except (OSError, subprocess.TimeoutExpired):
            return []
        return [name.strip() for name in done.stdout.decode("utf-16-le", "ignore").lstrip("\ufeff").splitlines() if name.strip()]

    if os.name != "nt" or not shutil.which("wsl.exe"):
        return [], []
    every, running = [name for name in names() if not name.startswith("docker-desktop")], names("--running")
    return [name for name in every if name in running], [name for name in every if name not in running]


def linux_places(home: Path) -> list[tuple[str, Path]]:
    """Where other programs keep their models in the home folder of a person on Linux."""
    return [("llama.cpp", home / ".cache/llama.cpp"), ("GPT4All", home / ".local/share/nomic.ai/GPT4All"),
            ("Basalt", home / "basalt/models"), ("Tintero", home / "tintero/models")]


def wsl_places() -> list[tuple[str, Path]]:
    """The folders with models of the Linux systems that are running inside Windows. Only those that are there and can be read."""
    found = []
    for name in distributions()[0]:
        root = Path(rf"\\wsl.localhost\{name}")
        rows = [("Ollama", root / folder) for folder in SERVED]
        try:
            homes = sorted((root / "home").iterdir())
        except OSError:
            homes = []
        for home in homes:
            rows += [("Ollama", home / ".ollama/models"), ("LM Studio", home / ".lmstudio/models"),
                     ("Hugging Face", home / ".cache/huggingface/hub"), *linux_places(home)]
        for place, folder in rows:
            try:
                os.scandir(folder).close()
            except OSError:
                continue
            found.append((f"{place} ({name})", folder))
    return found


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
                  ("GPT4All", local / "nomic.ai/GPT4All"), *wsl_places()]
    else:
        ollama += [Path("/") / folder for folder in SERVED]
        loose += [("llama.cpp", home / "Library/Caches/llama.cpp"), *linux_places(home)]
    return ollama, loose


def provider(name: str, source: str) -> dict:
    """Who published a model, and what says so: a code of texts.py."""
    return {"name": name, "source": source}


def cached(path: Path) -> str:
    """The repository that a file was downloaded from, if it is in the cache of Hugging Face: models--author--model/snapshots."""
    for part, inner in zip(path.parts, path.parts[1:]):
        if part.startswith("models--") and inner == "snapshots":
            return part[8:].replace("--", "/")
    return ""


def provider_of_path(place: str, path: Path, root: Path) -> dict | None:
    """The one in the folders: models--author--model of Hugging Face, or author/model of LM Studio."""
    if "/" in (repository := cached(path)):
        return provider(repository.split("/")[0], "hugging_face")
    for part in path.parts:
        if found := re.fullmatch(r"(?:models--)?([\w.-]+?)--.+", part):
            return provider(found[1], "folder")
    inner = path.relative_to(root).parts if place.startswith("LM Studio") and path.is_relative_to(root) else ()
    return provider(inner[0], "folder") if len(inner) > 2 else None


def repository_of_path(place: str, path: Path, root: Path) -> list[str]:
    """The repository of Hugging Face that the folders are named after. In LM Studio they can also be a person's own, with
    private names: only those of a known publisher count."""
    if "/" in (repository := cached(path)):
        return [repository]
    inner = path.relative_to(root).parts if place.startswith("LM Studio") and path.is_relative_to(root) else ()
    return ["/".join(inner[:2])] if len(inner) > 2 and inner[0].lower() in known.MAKERS | known.PUBLISHERS else []


def repositories_of_header(values: dict) -> list[str]:
    """Those that the file says it comes from: first the model it was made from, then its own."""
    keys = sorted(key for key in values if re.fullmatch(r"general\.base_model\.\d+\.repo_url", key)) + ["general.repo_url"]
    found = [re.match(r"https://huggingface\.co/([\w.-]+/[\w.-]+)", str(values.get(key))) for key in keys]
    return [row[1] for row in found if row]


def provider_of_header(values: dict) -> dict | None:
    """The one that the file declares."""
    name = next((values[key] for key in ("general.quantized_by", "general.organization", "general.author") if isinstance(values.get(key), str) and values[key].strip()), "")
    return provider(name.strip()[:100], "file") if name else None


def template(label: str, text: str, engine: str = "jinja", **more) -> dict:
    return {"label": label, "text": text, "engine": engine, **more}


def model_templates(found: dict[str, str], origin, active: bool = True) -> list[dict]:
    return [template("model", text, variant=name, active=active, origin=str(origin)) for name, text in found.items()]


def header_templates(path: Path, values: dict, active: bool = True) -> list[dict]:
    return model_templates(gguf_header.templates(values), f"{path} (tokenizer.chat_template)", active)


# --- Ollama -----------------------------------------------------------------------------------------------------------
def is_ollama(folder: Path) -> bool:
    return (folder / "blobs").is_dir() and any((folder / name).is_dir() for name in ("manifests", "manifests-v2"))


def ollama_name(path: str) -> str:
    """The name Ollama shows: registry.ollama.ai/library/deepseek-r1/32b is deepseek-r1:32b."""
    host, *rest, tag = path.split("/")
    known = host in ("registry.ollama.ai", "ollama.com")
    parts = rest[1:] if known and rest[:1] == ["library"] else rest if known else [host, *rest]
    return "/".join(parts) + ":" + tag


def ollama_provider(path: str) -> dict:
    """The one in the address that Ollama downloaded the model from. The models made on this computer also have that of its library."""
    host, owner, model, _tag = path.split("/")
    if host in ("registry.ollama.ai", "ollama.com"):
        return provider("Ollama", "library" if model in known.LIBRARY else "local") if owner == "library" else provider(owner, "ollama")
    return provider(owner, "hugging_face" if host in ("hf.co", "huggingface.co") else "address")


def layers_of(data: bytes, blobs: Path | None = None) -> list[dict]:
    """The parts of a model according to its manifest. It can be a list of others, one for each program that runs the model:
    then, those of all that are in `blobs`."""
    try:
        whole = json.loads(data)
        if blobs and whole.get("manifests"):
            others = [blobs / "-".join(("sha256", DIGEST.fullmatch(row["digest"])[1])) for row in whole["manifests"]]
            here = [path for path in others if path.is_file() and path.stat().st_size <= MAX_JSON]
            if not here:
                raise FileNotFoundError(others[0])
            return [layer for path in here for layer in layers_of(path.read_bytes())]
        rows = whole.get("layers") or []
        if all(DIGEST.fullmatch(row["digest"]) and isinstance(row["mediaType"], str) and isinstance(row.get("size", 0), int) for row in rows):
            return rows
    except (ValueError, KeyError, TypeError, AttributeError):
        pass
    raise Unreadable("bad_manifest")


def ollama_part(kind: str, text: str, origin: str) -> dict:
    """A template, or fixed text: the instructions (system) or the example messages (messages)."""
    return template("ollama", text, "jinja" if "{%" in text else "go", origin=origin) if kind == "template" else template(kind, text, "text", origin=origin)


def extra(code: str, name: str = "") -> dict:
    """Something that comes with a model and changes it, or runs with it: a code of texts.py and its file."""
    return {"code": code, "name": name}


def modelfile_parts(text: str, origin: str) -> tuple[list[dict], list[dict]]:
    """The sources of a Modelfile, and its adapters."""
    rows = [(kind.lower().replace("message", "messages"), (long or short).strip().strip('"')) for kind, long, short in ORDER.findall(text)]
    return ([ollama_part(kind, value, origin) for kind, value in rows if value and kind != "adapter"],
            [extra("adapter", value) for kind, value in rows if value and kind == "adapter"])


def ollama_sources(folder: Path, layers: list[dict]) -> tuple[list[dict], list[dict | None], list[dict]]:
    """What an Ollama model brings: its template, its instructions, and the template and the vocabulary inside each GGUF. Also
    the values of each GGUF: there can be several, one for each program that runs the model."""
    def blob(layer: dict) -> Path:
        return folder / "blobs" / layer["digest"].replace(":", "-")

    sources, own, tables, headers = [], False, [], []
    for layer in layers:
        kind = layer["mediaType"].rsplit(".", 1)[-1]
        if kind in ("template", "system", "messages"):
            if blob(layer).stat().st_size > MAX_JSON:
                raise Unreadable("header_size")
            own = own or kind == "template"
            sources.append(ollama_part(kind, blob(layer).read_text("utf-8", "replace"), str(blob(layer))))
    for layer in layers:
        if layer["mediaType"].endswith("image.model"):
            values = gguf_header.texts(blob(layer))
            sources += header_templates(blob(layer), values, active=not own)
            tables.append(vocabulary.of_header(values, str(blob(layer))))
            headers.append(values)
    if not sources and not any(layer["mediaType"].endswith("image.model") for layer in layers):
        raise Unreadable("unknown_parts")  # Nothing has been read: it cannot be taken for clean.
    return sources, tables, headers


def ollama_models(folder: Path, stopped, place: str = "Ollama", told=lambda part: None) -> list[dict]:
    """The models of an Ollama folder. It uses two manifest folders at once and a model may be in only one: both are read.
    Those of a model are always at host/owner/model/tag: the system leaves files of its own in other places."""
    rows, files = {}, [(root, path) for root in (folder / "manifests", folder / "manifests-v2") for path in files_of(root, stopped)
                       if len(path.relative_to(root).parts) == 4]
    for number, (root, path) in enumerate(files):
        if stopped():
            raise Stopped
        told(number / len(files))
        name = ollama_name(path.relative_to(root).as_posix())
        entry = {"place": place, "name": name, "size": None, "path": str(path), "provider": ollama_provider(path.relative_to(root).as_posix())}
        try:
            layers = layers_of(path.read_bytes(), folder / "blobs")
            entry["size"] = sum(row.get("size", 0) for row in layers)
            entry["sources"], entry["vocabularies"], headers = ollama_sources(folder, layers)
            parts = path.relative_to(root).parts
            entry["repositories"] = list(dict.fromkeys(row for header in headers for row in repositories_of_header(header)))
            entry["repositories"] += ["/".join(parts[1:3])] * (parts[0] in ("hf.co", "huggingface.co"))
            if entry["provider"]["source"] == "library":  # Even so, a person may have put a name of their own to the version, or to the file.
                names = [*(header.get("general.name", "") for header in headers), name.replace(":latest", "").replace(":", "-")]
                entry["search"] = [text for text in dict.fromkeys(names) if known.is_public(text)]
            kinds = [row["mediaType"].rsplit(".", 1)[-1] for row in layers]
            entry["extras"] = [extra("adapter")] * ("adapter" in kinds)
            entry["unseen"] = [*UNSEEN, *["vision"] * ("projector" in kinds)]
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
def basalt_parts(path: Path) -> tuple[list[dict], dict | None, bool]:
    """The template and the vocabulary stored in a .basalt, in their own sections or among the values of the GGUF it came
    from, and whether it also sees images."""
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

        own, vocab, merges, sees = "tokenizer/chat_template.jinja", "tokenizer/vocab.json", "tokenizer/merges.txt", "vision/mmproj" in parts
        values = json.loads(read("meta")).get("gguf_kv") or {} if "meta" in parts and not (own in parts and vocab in parts) else {}
        values = {key: value if isinstance(value, str) else "\0".join(map(str, value)).encode("utf-8", "replace")
                  for key, value in values.items() if isinstance(value, str) or (key in gguf_header.KEPT and isinstance(value, list))}
        if own in parts:
            sources = model_templates({"": read(own).decode("utf-8", "replace")}, f"{path} ({own})")
        else:
            sources = header_templates(path, values)
        if vocab in parts:
            table = vocabulary.of_texts(read(vocab).decode("utf-8", "replace"), read(merges).decode("utf-8", "replace") if merges in parts else "", f"{path} ({vocab})")
        else:
            table = vocabulary.of_header(values, str(path))
        return sources, table, sees


def folder_templates(folder: Path) -> dict[str, tuple[str, str]]:
    """The templates of a model in Hugging Face format, which keeps them loose or inside a JSON: each text and its file."""
    found = {path.stem.replace("chat_template", ""): (path.read_text("utf-8", "replace"), path.relative_to(folder).as_posix())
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
                if isinstance(text, str) and text not in (other for other, _file in found.values()):
                    found[f"{key} {name}".strip() if key in found else key] = text, name
    return found


def is_pickle(path: Path) -> bool:
    """Weights that are opened by running what they say. Other programs also call their files .bin."""
    if path.suffix.lower() not in PICKLES or not path.is_file():
        return False
    with open(path, "rb") as source:
        return source.read(4).startswith((b"\x80", b"PK\x03\x04"))


def folder_extras(folder: Path) -> tuple[list[dict], bool]:
    """What comes with a model in Hugging Face format, and whether it also sees images."""
    configs = []
    for name in ("config.json", "tokenizer_config.json", "processor_config.json"):
        path = folder / name
        if path.is_file() and path.stat().st_size <= MAX_JSON:
            value = json.loads(path.read_text("utf-8", "replace"))
            configs += [value] * isinstance(value, dict)
    found = [extra("adapter", path.name) for path in sorted(folder.glob("adapter_model*"))]
    found += [extra("code", path.name) for path in sorted(folder.glob("*.py"))]
    found += [extra("pickle", path.name) for path in sorted(folder.iterdir()) if is_pickle(path)]
    for config in configs:  # "author/model--file.Class" is code of another repository. A tokenizer gives a list of classes, and an old one only that.
        listed = config.get("auto_map")
        for value in listed.values() if isinstance(listed, dict) else [listed]:
            for row in value if isinstance(value, list) else [value]:
                if isinstance(row, str) and "--" in row and extra("remote_code", row.split("--")[0]) not in found:
                    found.append(extra("remote_code", row.split("--")[0]))
    return found, any("vision_config" in config for config in configs)


def of_a_folder(path: Path) -> bool:
    """Whether folder_templates() already reads this template with the rest of its model."""
    folder = path.parent.parent if path.parent.name == "additional_chat_templates" else path.parent
    return (folder != path.parent or path.name.startswith("chat_template")) and any(
        (folder / name).is_file() for name in ("tokenizer_config.json", "chat_template.jinja"))


def folder_name(folder: Path) -> str:
    """The name of the model of a folder. The Hugging Face cache stores it as models--author--model."""
    if repository := cached(folder):
        return repository
    return f"{folder.parent.name}/{folder.name}" if folder.name.startswith("tokenizer") else folder.name


def loose_models(place: str, root: Path, stopped, told=lambda part: None) -> list[dict]:
    """The models of a folder, or that of a file: GGUF, Basalt, Hugging Face format, a Modelfile or a loose template."""
    found, folders, beside = [], set(), []
    files = files_of(root, stopped) if root.is_dir() else [root]
    for number, path in enumerate(files):
        if stopped():
            raise Stopped
        told(number / len(files))
        kind, single = path.suffix.lower(), path == root
        in_folder = path.name in ("tokenizer_config.json", "chat_template.jinja") and not (single and kind == ".jinja")
        recipe = is_modelfile(path.name)  # Loose templates are only looked for where the person says: programs carry many of their own.
        loose = not place and kind in (".jinja", ".gotmpl") and not of_a_folder(path)
        if not (kind in (".gguf", ".basalt") or in_folder or recipe or loose or single) or not path.is_file():
            continue
        entry = {"place": place, "name": path.stem, "size": path.stat().st_size, "path": str(path), "extras": [], "unseen": list(UNSEEN),
                 "provider": provider_of_path(place, path, root), "repositories": repository_of_path(place, path, root)}
        try:
            if kind == ".gguf":
                values = gguf_header.texts(path)
                if not gguf_header.is_chat_model(values):
                    beside.append((path, gguf_header.companion(values)))
                    continue  # A part of another model, such as its vision: it does not chat.
                entry["sources"], entry["vocabularies"] = header_templates(path, values), [vocabulary.of_header(values, str(path))]
                entry["provider"] = entry["provider"] or provider_of_header(values)
                entry["repositories"] = repositories_of_header(values) + entry["repositories"]
            elif kind == ".basalt":
                entry["sources"], table, sees = basalt_parts(path)
                entry["vocabularies"] = [table]
                entry["unseen"] += ["vision"] * sees
            elif in_folder:
                if path.parent in folders:
                    continue
                folders.add(path.parent)
                entry.update(name=folder_name(path.parent), size=None, path=str(path.parent))
                entry["sources"] = [row for variant, (text, file) in folder_templates(path.parent).items() for row in model_templates({variant: text}, path.parent / file)]
                entry["vocabularies"] = [vocabulary.of_folder(path.parent)]
                entry["extras"], sees = folder_extras(path.parent)
                entry["unseen"] += ["vision"] * sees
                if not entry["sources"] and not single and all(row["code"] == "pickle" for row in entry["extras"]):
                    continue  # A model that does not chat, such as those that search for similar texts.
            elif recipe or kind in (".jinja", ".gotmpl", ".txt"):
                if entry["size"] > MAX_JSON:
                    raise Unreadable("header_size")
                text = path.read_text("utf-8", "replace")
                if recipe:
                    sources, adapters = modelfile_parts(text, str(path))
                    entry.update(name=f"{path.parent.name}/{path.name}", sources=sources, extras=adapters, unseen=["base"])
                    if not sources and not adapters and not single:
                        continue  # It only says which model it starts from.
                elif loose and not single and not CHATS.search(text):
                    continue
                else:
                    entry["unseen"] = []
                    entry["sources"] = [template("file", text, "go" if "{%" not in text and "{{ ." in text else "jinja", origin=str(path))]
            else:
                raise Unreadable("unknown_file")
        except Unreadable as exc:
            entry["error"] = exc.args[0]
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            entry["error"] = "damaged"
        found.append(entry)
    for path, kind in beside:  # An adapter, or the vision, is for the GGUF models of its folder.
        for entry in found:
            if kind and entry["path"].lower().endswith(".gguf") and Path(entry["path"]).parent == path.parent:
                if kind == "adapter":
                    entry["extras"].append(extra(kind, path.name))
                elif kind not in entry["unseen"]:
                    entry["unseen"].append(kind)
    return found


def searched(paths: list[str], computer: bool) -> list[tuple[str, Path, bool]]:
    """Where it looks: the given paths and, with `computer`, the folders the person has added and the usual ones.
    Each with the program it belongs to and whether somebody has asked for it, and so should be there."""
    places_ = [("", Path(path).expanduser(), True) for path in dict.fromkeys([*paths, *(settings.folders() if computer else ())])]
    if computer:
        ollama, loose = places()
        places_ += [("Ollama", folder, False) for folder in ollama] + [(place, folder, False) for place, folder in loose]
    return places_


def find(paths: list[str], computer: bool, stopped=lambda: False, told=lambda place, part: None) -> tuple[list[dict], list[dict]]:
    """The models of the given paths and, with `computer`, those of this computer. Also what could not be looked at,
    as texts.py keys with their values. Each model says in "root" which path it was found through.
    `told(place, part)` says where it is and which part of the search is done, from 0 to 1."""
    found, problems, folders, seen = [], [], set(), set()
    every = searched(paths, computer)
    for number, (place, folder, asked) in enumerate(every):
        def step(part: float, number=number, name=place or folder.name) -> None:
            told(name, (number + part) / len(every))

        step(0)
        try:
            real = folder.resolve()
            if real in folders:
                continue
            folders.add(real)
            if stat.S_ISDIR(folder.stat().st_mode):
                os.scandir(folder).close()  # Without permission it fails here, instead of looking empty.
            rows = ollama_models(folder, stopped, place or "Ollama", step) if place == "Ollama" or is_ollama(folder) else loose_models(place, folder, stopped, step)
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
