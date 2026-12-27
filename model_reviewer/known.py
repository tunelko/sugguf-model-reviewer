"""The public names that this program knows. The names that people give to their own folders and models are private: of
those that it reads on this computer, only the ones here are ever looked for on Hugging Face."""
from __future__ import annotations

import re

# Who makes models. Only their repositories count as official.
MAKERS = {name.lower() for name in """Qwen deepseek-ai meta-llama google mistralai microsoft nvidia openai ibm-granite zai-org THUDM moonshotai
thinkingmachines tiiuae HuggingFaceTB allenai CohereLabs CohereForAI internlm baidu tencent ByteDance-Seed MiniMaxAI stabilityai 01-ai LiquidAI ai21labs
upstage LGAI-EXAONE bigcode apple xai-org stepfun-ai XiaomiMiMo inclusionAI openbmb ServiceNow-AI NousResearch arcee-ai kakaocorp naver-hyperclovax
databricks Snowflake Salesforce EleutherAI utter-project swiss-ai BSC-LT""".split()}

# Who publishes converted copies of them.
PUBLISHERS = {name.lower() for name in """lmstudio-community unsloth bartowski TheBloke mradermacher ggml-org MaziyarPanahi QuantFactory second-state
mlx-community tensorblock DevQuasar Mungert DavidAU huihui-ai cognitivecomputations dphn failspy mlabonne TheDrummer LoneStriker Triangle104
prithivMLmods RichardErkhov NexaAIDev gaianet""".split()}

# The library of Ollama, from https://ollama.com/library on 27 December 2026. Ollama gives the same address to the models that a person makes.
LIBRARY = frozenset("""alfred all-minilm athene-v2 autotrust-jev aya aya-expanse bakllava beam bespoke-minicheck bge-large bge-m3 bonsai-2 clef clef-2 clef-flash
codebooga codegeex4 codegemma codellama codeqwen codestral codeup cogito cogito-2.1 command-a command-r command-r-plus command-r7b command-r7b-arabic d1 d1-omni
d3 d3.1-nano dbrx deepcoder deepscaler deepseek-coder deepseek-coder-v2 deepseek-llm deepseek-ocr deepseek-r1 deepseek-v2 deepseek-v2.5 deepseek-v3 deepseek-v3.1
deepseek-v4-pro deepseek-v4.1-flash devstral devstral-2 devstral-small-2 dolphin-llama3 dolphin-mistral dolphin-mixtral dolphin-phi dolphin3 dolphincoder duckdb-nsql
embeddinggemma embeddinggemma-2 embeddinggemma-biomed ergo everythinglm exaone-deep exaone3.5 falcon falcon2 falcon3 firefunction-v2 flint flint-1.1 functiongemma
gemma gemma2 gemma3 gemma3n gemma4 glm-4.7-flash glm-5.2 glm-5.3 glm-5.3-flash glm-5.4 glm-ocr glm4 goliath gpt-oss gpt-oss-safeguard granite-code granite-embedding
granite3-dense granite3-guardian granite3-moe granite3.1-dense granite3.1-moe granite3.2 granite3.2-vision granite3.3 granite4 granite4.1 granite4.1-guardian granite4.2
hermes3 hy4 inkling-2-mini inkling-2-small internlm2 kev kimi-k2.6 kimi-k2.7-code kimi-k3 kimi-k3.1-pro laguna-s-2.1 laguna-xs-2.1 laguna-xs.2 laya lfm2 lfm2.5
lfm2.5-thinking lfm3 lfm3-audio lfm3-omni lfm3-vl llama-guard3 llama-pro llama2 llama2-chinese llama2-uncensored llama3 llama3-chatqa llama3-gradient
llama3-groq-tool-use llama3.1 llama3.2 llama3.2-vision llama3.3 llama4 llava llava-llama3 llava-phi3 magicoder magistral marco-o1 mathstral medgemma medgemma1.5
medgemma2 meditron medllama2 megadolphin mimo-v2.6 mimo-v2.6-flash mimo-v2.6-pro minicpm-v minicpm-v4.5 minicpm-v4.6 minimax-m3 minimax-m3.1-flash ministral-3 mistral
mistral-5-flash mistral-5-nano mistral-large mistral-large-4 mistral-medium-3.5 mistral-nemo mistral-openorca mistral-small mistral-small3.1 mistral-small3.2
mistrallite mixtral molmo3 molmoweb2 moondream muse-glimmer muse-glimmer-1.5 muse-spark-open mxbai-embed-large nemotron nemotron-3-nano nemotron-3-super
nemotron-3-ultra nemotron-3.5-bolt nemotron-3.5-decision nemotron-3.5-lightning nemotron-3.5-super nemotron-cascade-2 nemotron-mini nemotron3 neural-chat nexusraven
nimble nimble-v3 nomic-embed-text nomic-embed-text-v2-moe north-mini-code-1.0 notus notux nous-hermes nous-hermes2 nous-hermes2-mixtral nuextract olmo-3 olmo-3.1 olmo2
open-orca-platypus2 openchat opencoder openhermes openthinker orca-mini orca2 ornith ornith-1.5 paraphrase-multilingual phi phi3 phi3.5 phi4 phi4-mini
phi4-mini-reasoning phi4-reasoning phind-codellama phonon pplx-decider pplx-decider-flash qwen qwen2 qwen2-math qwen2.5 qwen2.5-coder qwen2.5vl qwen3 qwen3-coder
qwen3-coder-next qwen3-embedding qwen3-next qwen3-vl qwen3.5 qwen3.6 qwen3.8 qwen3.8-flash-next qwen4 qwq r1-1776 reader-lm reflection ripple-preview rnj-1 sailor2
samantha-mistral shieldgemma smallthinker smollm smollm2 snowflake-arctic-embed snowflake-arctic-embed2 solar solar-pro sqlcoder stable-beluga stable-code stablelm-zephyr
stablelm2 starcoder starcoder2 starling-lm strands-decider tev1 tinydolphin tinyllama translategemma tulu3 vicuna wizard-math wizard-vicuna wizard-vicuna-uncensored
wizardcoder wizardlm wizardlm-uncensored wizardlm2 xwinlm yarn-llama2 yarn-mistral yi yi-coder zephyr""".split())

WORD = re.compile(r"[^\W\d_]+|\d{5,}")  # A long number is nobody's version.
# Those of the names above, and those that say which version of a model it is.
WORDS = {word for name in (*MAKERS, *LIBRARY) for word in WORD.findall(name)} | set("""meta models model base instruct it chat hf gguf mlx cloud latest distill distilled
preview exp thinking reasoning vision vl omni audio mini nano small medium large xl max plus turbo ultra lite next qat fp bf int moe dense tools text code coder math
uncensored abliterated""".split())


def is_public(name: str) -> bool:
    """Whether a name has only words of public models, such as "Llama 3.2 3B Instruct" or "deepseek-r1-32b-q4_K_M"."""
    words = WORD.findall(name.lower())
    return any(len(word) > 1 for word in words) and all(len(word) == 1 or word in WORDS for word in words)
