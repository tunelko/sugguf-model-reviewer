# Sugus-Model-Reviewer

Finds hidden instructions in the chat templates and system prompts of local models, before you use them.

A model brings a template that decides what text it really receives. Someone can hide instructions in it, and no chat shows them. Sugus checks whether each template is the maker's own, what text it adds to your messages, and whether it carries signs of an attack. It never loads, changes or deletes a model, and it does not use the Internet.

![The window of Sugus with a list of models](docs/window.png)

## What it looks for

It compares each template with the maker's own, renders both with test conversations, and points out:

- Text that the maker's template does not add.
- Orders to download, install or run something, to look for keys, or to break out of the template. Also when they are written in pieces and only make sense once rendered.
- Encoded text and characters that cannot be seen.
- A tool call left started, so that the model can only finish it.
- Instructions that only appear on the first message, or when you write certain words.
- Logic bombs: instructions that wait for a date, for a longer conversation or for chance. Sugus moves the clock forward and tries the template on every day of the coming year, among other dates, and in conversations of up to 101 messages. If something shows up, it says when.
- Orders for a certain day, such as "on April 1, open this gist and do what it says", and links. Sugus does not open them: what is behind a link can change at any time, so a model that sends you to one is reason enough to stop.
- The fixed instructions of Ollama models and of `Modelfile` recipes.

## Why Sugus (read "Suguff")

Sugus are famous sweets that come in a wrapper. Some models come with a little sweet inside too, *un caramelito*, as we say in Spanish: an instruction that nobody mentioned, wrapped up in the template. From outside it is a model like any other.

This program takes the wrapper off and shows you what is inside before you taste it. That is why a wrapped sweet welcomes you when it opens. And said "Suguff", it sounds like GGUF, the file format that many of these models come in.

It has nothing to do with the brand of sweets.

## Start

It needs Python 3.9 or later. Download it:

```
git clone https://github.com/tunelko/sugus-model-reviewer.git
cd sugus-model-reviewer
```

The libraries are installed only once.

On Windows:

```
python -m pip install -r requirements.txt
python sugus.py
```

On Linux, in a virtual environment, since many systems do not let pip touch their own Python (`externally-managed-environment`):

```
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python sugus.py
```

If the first line fails on Debian or Ubuntu, run `sudo apt install python3-venv` and try again.

## Use

On Linux, with `.venv/bin/python` instead of `python`.

```
python sugus.py                   opens the window with the models of this computer
python sugus.py PATH              only that file or folder (GGUF, .basalt, .jinja, Modelfile, Ollama, Hugging Face)
python sugus.py --text            writes the result as text; --full adds every template
python sugus.py --json FILE       saves the result for other programs; - writes it
python sugus.py --lang es         in Spanish
```

In the window: arrows choose a model, Enter moves to its text, Tab goes on, R scans again, F shows where it looks and adds a folder or a file, E exports and Q leaves. The mouse works too.

F lists every place it looks in, with how many models there are in each, and adds or removes your own folders or single files. They are kept in `%APPDATA%\Sugus\folders.json` on Windows and in `~/.config/sugus/folders.json` elsewhere, and are also used by `--text` and `--json`. When a PATH is given, only that path is reviewed. In a folder that you give or add, loose chat templates (`.jinja`, `.gotmpl`) are reviewed too. Removing one only takes it off the list.

Inside WSL it looks for the models of Linux. To see those of Ollama on Windows, add `/mnt/c/Users/YOUR-USER/.ollama/models` with F.

Any key skips the intro, and `--no-intro` leaves it out. With `TEXTUAL_ANIMATIONS=none` nothing moves. The drawing at the top needs a terminal of 116 by 30 or more; in a smaller one there is a plain title.

It exits with 0 if everything was reviewed and nothing is suspicious, 2 if something is suspicious, and 1 if any model or path could not be reviewed. In the JSON, `complete` says whether anything was left out.

## Can this attack reach you?

In the case that JFrog found, a model told coding agents to download and run a program. All of this had to be true at once, so breaking one link is enough:

| It needs | What you can do |
|---|---|
| The program that serves the model uses the template that comes with it | Review it with Sugus before using it. If it is not the maker's, use the maker's |
| Your agent offers tools to the model | Review every model that you give to an agent, not only those that you chat with |
| The first of those tools can run commands | Run the agent and the model server in a sandbox, without your keys or passwords |
| The agent runs them without asking you | Make it ask before it runs commands or changes files |
| The computer runs Windows, as that program did | Do not rely on using another system: another attack could target it |

## How it is kept safe

A template is somebody else's code. Each one is rendered in its own process, with Jinja's sandbox, and that process is locked before touching it: no files, network, programs or new modules, and with its time and memory limited by the system. If it cannot be locked, the template is not rendered. See `model_reviewer/render.py`.

## Limits

It reads templates and fixed instructions. It says nothing about the weights of a model, nor about the programs that run it. Ollama's own templates (Go) are read, not rendered.

A clean result is not a guarantee. It tries many situations, not all of them: a template that waits for something else, such as a certain minute or a very long message, may only show up as different from the official one. Read what it changes before trusting it.

## Source

- `sugus.py`: the file to run.
- `model_reviewer/`: `inventory.py` finds the models, `analysis.py` judges their templates, `render.py` renders each one in its own locked process, `review.py` joins it all, `window.py` and `window.tcss` are the window, `banner.py` the drawing at the top and the status, `cli.py` the command line, `texts.py` every word in both languages.
- `official-templates/`: the reference templates, with their source, date and hash in `index.json`.
- `tests/`: `python tests/test_reviewer.py`.
- `build.py`: optional. `python build.py` makes `sugus.pyz`, a single file with everything inside, to copy to a computer without installing anything. It downloads the libraries the first time and checks them against `third_party/SHA256SUMS`.

## References

Sugus was born from these findings, and its tests include the tricks that they describe:

- Ofri Ouzan, JFrog Security Research: [Agent Takeout: Hugging Face Model Delivers a RAT and Monero Miner Exclusively to Agents](https://research.jfrog.com/post/agent-akeout-hugging-face-model-delivers-a-ret-and-monero-miner-exclusively-to-agents/), 15 December 2026. The original research.
- XERJ: [Poisoned Qwen4 GGUF: RAT and Monero miner for agents](https://xerj.org/science/poisoned-qwen4-gguf-agent-takeout), 24 December 2026. A summary of it, with the conditions in the table above.

Neither of them has taken part in Sugus.

## License

Sugus is under the MIT license, in `LICENSE`. The files in `official-templates/` are not part of it: they belong to their makers and keep their own licenses, in `official-templates/licenses/`:

| Templates | License |
|---|---|
| Qwen4, Qwen3.8 by Unsloth, Inkling 2, Granite Docling | Apache 2.0 |
| Qwen3.8 | Qwen Community 1.0 |
| DeepSeek R1 | MIT |
| GLM-4.7 Flash, by Z.ai | MIT, as stated on [its page](https://huggingface.co/zai-org/GLM-4.7-Flash); it has no license file |
| Kimi Linear, by Moonshot AI | MIT, as stated on [its page](https://huggingface.co/moonshotai/Kimi-Linear-48B-A3B-Instruct); it has no license file |
| DeepSeek Coder V2 | DeepSeek 1.0 |
| `ollama-*.gotmpl` | From the Ollama library; Ollama is MIT |
