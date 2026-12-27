"""Downloads the official vocabularies again, from the repositories of their makers, and rewrites official-vocabularies/.

  python make_vocabularies.py

It is optional: the program brings them already. It shows where each one comes from, and lets anybody check them. Each
source is a fixed version. When a vocabulary has several, all of them must give the same table."""
from datetime import date
import gzip
import hashlib
import json
from pathlib import Path
import tempfile
import urllib.request

from model_reviewer import vocabulary

TARGET = Path(__file__).resolve().parent / "official-vocabularies"
SITE = "https://huggingface.co/{}/resolve/{}/{}"
TOKENIZER, TIKTOKEN = ("tokenizer.json", "tokenizer_config.json"), ("tiktoken.model", "tokenizer_config.json")
OFFICIAL = (  # File, family, publisher, date of that version, and its sources: repository, version and files.
    ("qwen", "Qwen3.8 / Qwen4", "Qwen", "2026-12-08", (
        ("Qwen/Qwen3.8-Flash-Next", "812d96e10a0dd82b69d749e68693698cf6c36daa", TOKENIZER),
        ("Qwen/Qwen4-35B-A3B", "c93e56b88723044caa5fb44d752795e41f7a0cc8", TIKTOKEN))),
    ("inkling-2", "Inkling 2", "Thinking Machines", "2026-12-11", (("thinkingmachines/Inkling-2-Mini", "5703cc202c340ac1bfcaa761345d5fd4cfc1d21c", TOKENIZER),)),
    ("kimi-linear", "Kimi Linear", "Moonshot AI", "2025-12-16", (("moonshotai/Kimi-Linear-48B-A3B-Instruct", "e1df551a447157d4658b573f9a695d57658590e9", TIKTOKEN),)),
    ("glm-4.7-flash", "GLM-4.7 Flash", "Z.ai", "2026-01-29", (("zai-org/GLM-4.7-Flash", "7dd20894a642a0aa287e9827cb1a1f7f91386b67", TOKENIZER),)),
    ("deepseek-r1-qwen", "DeepSeek R1 (Qwen 32B)", "DeepSeek", "2025-02-24", (("deepseek-ai/DeepSeek-R1-Distill-Qwen-32B", "711ad2ea6aa40cfca18895e8aca02ab92df1a746", TOKENIZER),)),
    ("deepseek-coder-v2", "DeepSeek Coder V2", "DeepSeek", "2024-07-03", (("deepseek-ai/DeepSeek-Coder-V2-Lite-Instruct", "e434a23f91ba5b4923cf6c9d9a238eb4a08e3a11", TOKENIZER),)),
    ("granite-docling", "Granite Docling", "IBM", "2026-11-30", (("ibm-granite/granite-docling-258M", "cfc93c2fafd4b19bc7ea2f4206d4579d0ab9de6a", TOKENIZER),)),
)


def download(repository: str, version: str, names: tuple[str, ...]) -> tuple[dict, list[dict]]:
    """The vocabulary of one source, and the files it was read from with their hashes."""
    files = []
    with tempfile.TemporaryDirectory() as folder:
        for name in names:
            address = SITE.format(repository, version, name)
            with urllib.request.urlopen(address, timeout=60) as answer:
                data = answer.read()
            Path(folder, name).write_bytes(data)
            files.append({"source": address, "sha256": hashlib.sha256(data).hexdigest()})
        return vocabulary.of_folder(Path(folder)), files


def main() -> None:
    TARGET.mkdir(exist_ok=True)
    rows = []
    for name, family, publisher, version_date, sources in OFFICIAL:
        found = [download(*source) for source in sources]
        tables = {row["tokens"] for row, _ in found}
        if len(tables) != 1:
            raise SystemExit(f"The sources of {name} do not give the same vocabulary")
        tokens, merges = tables.pop(), next((row["merges"] for row, _ in found if row["merges"]), None)
        (TARGET / f"{name}.gz").write_bytes(gzip.compress(tokens, 9, mtime=0))
        rows.append({"file": f"{name}.gz", "family": family, "publisher": publisher, "date": version_date, "source": found[0][1][0]["source"],
                     "files": [file for _, files in found for file in files], "sha256": hashlib.sha256(tokens).hexdigest(), "merges": merges})
        print(f"{family}: {len(tokens.split(bytes(1)))} entries")
    index = {"downloaded": date.today().isoformat(), "vocabularies": rows}
    (TARGET / "index.json").write_text(json.dumps(index, ensure_ascii=False, indent=1) + "\n", "utf-8", newline="\n")


if __name__ == "__main__":
    main()
