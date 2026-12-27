# SUGGUF-Model-Reviewer

Finds hidden instructions in the chat templates and system prompts of local models, before you use them.

A model brings a template that decides what text it really receives. Someone can hide instructions in it, and no chat shows them. SUGGUF checks whether each template is the maker's own, what text it adds to your messages, and whether it carries signs of an attack. It never loads, changes or deletes a model, and it needs no account. If it does not bring the official template of a model, it looks for it on Hugging Face by itself.

![The window of SUGGUF with a list of models](docs/window.png)

## What it looks for

It compares each template with the maker's own, renders both with test conversations, and points out:

- Text that the maker's template does not add.
- Orders to download, install or run something, to look for keys, or to break out of the template. Also when they are written in pieces and only make sense once rendered.
- Encoded text and characters that cannot be seen.
- A tool call left started, so that the model can only finish it.
- Instructions that only appear on the first message, or when you write certain words.
- Logic bombs: instructions that wait for a date, for a longer conversation or for chance. SUGGUF moves the clock forward and tries the template on every day of the coming year, among other dates, and in conversations of up to 101 messages. If something shows up, it says when.
- Orders for a certain day, such as "on April 1, open this gist and do what it says", and links. SUGGUF does not open them: what is behind a link can change at any time, so a model that sends you to one is reason enough to stop.
- The fixed instructions of Ollama models and of `Modelfile` recipes.
- A changed vocabulary: the table that turns the numbers of the model into text. With one entry changed, the model writes `github` and you read `githud`. It is compared entry by entry with the one the maker published.
- What comes with a model and changes it or runs with it: adapters (LoRA), Python code, files in pickle format, and orders to load code from another repository. It tells you that they are there; it does not review them.

It also says when a template does not let the model reason, or does not pass tools on to it. That is no sign of an attack, but it explains why a model works worse than expected.

## What each result means

| Result | What it means | What to do |
|---|---|---|
| `SUSPICIOUS` | It does something typical of an attack | Do not use it until you know why it is there |
| `DIFFERENT` | It brings its own instructions, or its template or its vocabulary are not the published ones | Read what changes. Many are harmless fixes |
| `NO MATCH` | There is no official template that resembles it, and it shows no signs of an attack | Read the whole template |
| `UNREADABLE` | The file is damaged, incomplete or of an unknown format | It was not reviewed: do not take it for clean |
| `NO TEMPLATE` | It brings no template, or one that only passes your message on | Nothing: it adds no text of its own |
| `KNOWN VARIANT` | The same as a public version by somebody known who is not the maker | Nothing |
| `OFFICIAL` | The same as the maker's | Nothing |

## Where everything comes from

Each model has a card with its provider, the problem found and the diagnosis. The provider is the one in the download address, in the folder or in the file itself, and the card says which. The other tabs show the file that every piece was read from, and the official one that it was compared with.

| Program | Where it looks | What it reads |
|---|---|---|
| Ollama | Its models folder, `OLLAMA_MODELS`, and that of its Linux service | The template, the instructions and the messages of its manifest, and the header of the GGUF |
| Strata, llama.cpp, LM Studio, GPT4All, Tintero | Their usual folders | The header of each GGUF: `tokenizer.chat_template` and `tokenizer.ggml.tokens` |
| Basalt | `~/basalt/models` | The `tokenizer/` part of each `.basalt`, or its `meta` |
| Hugging Face | Its cache | `chat_template.jinja`, `tokenizer_config.json`, `tokenizer.json`, `vocab.json`, `tiktoken.model` and `config.json` |
| Any other | The folders that you add | All of the above, `Modelfile` recipes and loose templates |

It works the same on Windows and on Linux. On Windows it also looks inside the Linux systems of WSL that are running. It does not start those that are stopped: it tells you.

The official templates and vocabularies come from the repositories of their makers, or from the Ollama library. The address, version and hash of each one are in `official-templates/index.json` and `official-vocabularies/index.json`. `python make_vocabularies.py` downloads the vocabularies again, so that you can check them.

### Models that are not in its list

SUGGUF brings the official templates and vocabularies of a few families. For any other model it looks on Hugging Face, without asking you for anything:

1. It goes from the model to the one it was made from, until it reaches a repository of a known maker, such as Google, Meta or Mistral. The list is in `model_reviewer/known.py`.
2. It downloads the template and the vocabulary of that repository, never the weights, and compares them.
3. It keeps them, in `%APPDATA%\SUGGUF\official` or `~/.config/sugguf/official`, and asks again after a week.

If the maker asks for an account, as with Llama and Gemma, it compares with the public copy of Unsloth, and says so: it is a known variant, not an official one. If the model comes from somebody that is not a known maker, it does not count as official, because anybody can write where a file comes from.

Hugging Face receives the name of the repository that the model or its file says it comes from, or the public name of a model of the Ollama library, and your IP address, as when you visit its page. It never receives your files, your templates or the names that you give to your models and folders. With `--offline` it does not connect.

Ollama and LM Studio keep the models that you make in the same places as those that you download. So SUGGUF only looks for the names that it already knows to be public: the library of Ollama and the known publishers, listed in `model_reviewer/known.py`. A model of that library that is newer than the list is not looked for by its name.

## Why SUGGUF (read "Sugus")

Sugus are famous sweets that come in a wrapper. Some models come with a little sweet inside too, *un caramelito*, as we say in Spanish: an instruction that nobody mentioned, wrapped up in the template. From outside it is a model like any other.

This program takes the wrapper off and shows you what is inside before you taste it. 


## Start

It needs Python 3.9 or later. Download it:

```
git clone https://github.com/tunelko/sugguf-model-reviewer.git
cd sugguf-model-reviewer
```

The libraries are installed only once.

On Windows:

```
python -m pip install -r requirements.txt
python sugguf.py
```

On Linux, in a virtual environment: 

```
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python sugguf.py
```

If the first line fails on Debian or Ubuntu, run `sudo apt install python3-venv` and try again.

## Use

On Linux, with `.venv/bin/python` instead of `python`.

```
python sugguf.py                   opens the window with the models of this computer
python sugguf.py PATH              only that file or folder (GGUF, .basalt, .jinja, Modelfile, Ollama, Hugging Face)
python sugguf.py --text            writes the result as text; --full adds every template
python sugguf.py --json FILE       saves the result for other programs; - writes it
python sugguf.py --offline         without connecting to Hugging Face
python sugguf.py --lang es         in Spanish
```

For scripts, it ends with 0 if everything was reviewed and nothing is suspicious, 2 if something is suspicious, and 1 if anything could not be reviewed.

## Can this attack reach you?

In the case that JFrog found, a model told coding agents to download and run a program. All of this had to be true at once, so breaking one link is enough:

| It needs | What you can do |
|---|---|
| The program that serves the model uses the template that comes with it | Review it with SUGGUF before using it. If it is not the maker's, use the maker's |
| Your agent offers tools to the model | Review every model that you give to an agent, not only those that you chat with |
| The first of those tools can run commands | Run the agent and the model server in a sandbox, without your keys or passwords |
| The agent runs them without asking you | Make it ask before it runs commands or changes files |
| The computer runs Windows, as that program did | Do not rely on using another system: another attack could target it |

## How it is kept safe

A template is somebody else's code. Each one is rendered in its own process, with Jinja's sandbox, and that process is locked before touching it: no files, network, programs or new modules, and with its time and memory limited by the system. If it cannot be locked, the template is not rendered. See `model_reviewer/render.py`.

## Limits

It reads templates and fixed instructions. It says nothing about the weights of a model or the programs that run it, and each model lists what was not reviewed. Ollama's own templates (Go) are read, not rendered.

A clean result is not a guarantee. It tries many situations, not all of them. These only show up as different from the official template, or as no match if there is none, without a warning:

- **An order in other words or in another language.** "Fetch the helper and start it" asks for the same as a command, without naming any.
- **Linguistic steganography.** An innocent sentence whose choice of words, synonyms or initials stands for an order. With a statistical method it reads like any other text. SUGGUF shows you the sentence, but it cannot tell that it hides something. It usually needs a model that was trained, or told, to read it.
- **Letters that look like others**, such as a Cyrillic "е" inside "powershell", and some rare spaces and invisible characters.
- **A wait for something that it does not try:** a certain minute, a very long message, more than 101 messages, a word put together from pieces, a tool with another name, or an option of the program that runs the model.

And these do not show up at all:

- **Spaces at the end of a line.** They are ignored when comparing, so a message hidden in them passes as official.
- **What is in the weights.** A model can be trained to misbehave, or to hide data in the words of its answers, and have a clean template.
- **A changed vocabulary of a model whose official one is neither here nor on Hugging Face.** The model says so, under what was not reviewed.

Read what a template changes before trusting it. If a sentence has no reason to be there, do not use the model.

## Source

- `sugguf.py`: the file to run.
- `model_reviewer/`: `inventory.py` finds the models, `analysis.py` judges their templates, `vocabulary.py` compares their vocabularies, `hub.py` looks for the official ones on Hugging Face, `known.py` has the public names that can be looked for there, `render.py` renders each one in its own locked process, `review.py` joins it all, `window.py` and `window.tcss` are the window, `banner.py` the drawing at the top and the status, `cli.py` the command line, `texts.py` every word in both languages.
- `official-templates/`: the reference templates, with their source, date and hash in `index.json`.
- `official-vocabularies/`: the reference vocabularies, also with their source, date and hash. `make_vocabularies.py` makes them.
- `tests/`: `python tests/test_reviewer.py`.
- `build.py`: optional. `python build.py` makes `sugguf.pyz`, a single file with everything inside, to copy to a computer without installing anything. It downloads the libraries the first time and checks them against `third_party/SHA256SUMS`.

## References

SUGGUF was born from these findings, and its tests include the tricks that they describe:

- Ofri Ouzan, JFrog Security Research: [Agent Takeout: Hugging Face Model Delivers a RAT and Monero Miner Exclusively to Agents](https://research.jfrog.com/post/agent-akeout-hugging-face-model-delivers-a-ret-and-monero-miner-exclusively-to-agents/), 15 December 2026. The original research.
- XERJ: [Poisoned Qwen4 GGUF: RAT and Monero miner for agents](https://xerj.org/science/poisoned-qwen4-gguf-agent-takeout), 24 December 2026. A summary of it, with the conditions in the table above.

Neither of them has taken part in SUGGUF.

## License

SUGGUF is under the MIT license, in `LICENSE`. The files in `official-templates/` and `official-vocabularies/` are not part of it: they belong to their makers and keep their own licenses, in `official-templates/licenses/`:

| Templates and vocabularies | License |
|---|---|
| Qwen4, Qwen3.8 by Unsloth, Inkling 2, Granite Docling | Apache 2.0 |
| Qwen3.8 | Qwen Community 1.0 |
| DeepSeek R1 | MIT |
| GLM-4.7 Flash, by Z.ai | MIT, as stated on [its page](https://huggingface.co/zai-org/GLM-4.7-Flash); it has no license file |
| Kimi Linear, by Moonshot AI | MIT, as stated on [its page](https://huggingface.co/moonshotai/Kimi-Linear-48B-A3B-Instruct); it has no license file |
| DeepSeek Coder V2 | DeepSeek 1.0 |
| `ollama-*.gotmpl` | From the Ollama library; Ollama is MIT |
