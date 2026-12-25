"""Kimmy's words: Google's Gemma 4 (Apache 2.0) with his rules of conversation."""
import os, re, threading, time

import spaces
import torch
from huggingface_hub import hf_hub_download
from llama_cpp import Llama
from transformers import AutoModelForImageTextToText, AutoTokenizer

from rules import RULES


def processors():
    """How many processors this container may really use; the machine it shares has many more, and using that number makes everything crawl."""
    try:
        most, per = open("/sys/fs/cgroup/cpu.max").read().split()
        return max(1, round(int(most) / int(per)))
    except (OSError, ValueError):
        return min(4, len(os.sched_getaffinity(0)))


CPUS = processors()
torch.set_num_threads(min(CPUS, 4))
# Gemma 4 26B only uses a small part of itself for each word, so it answers in seconds on ordinary processors.
# While it is busy with someone else, a smaller sister answers on the graphics card, which is free for a few minutes per visitor per day.
main = Llama(hf_hub_download("google/gemma-4-26B-A4B-it-qat-q4_0-gguf", "gemma-4-26B_q4_0-it.gguf"), n_ctx=2048, n_batch=512, n_threads=min(CPUS, 16), n_threads_batch=min(CPUS, 16), verbose=False)
main_lock = threading.Lock()
MODEL = "google/gemma-4-E4B-it"
tok = AutoTokenizer.from_pretrained(MODEL)
llm = AutoModelForImageTextToText.from_pretrained(MODEL, dtype=torch.bfloat16).to("cuda").eval()

start = lambda lang: "<bos><|turn>system\n" + RULES[lang] + "\n"
tokens = lambda text: main.tokenize(text.encode(), add_bos=False, special=True)
read, now_in = {}, None                                    # the rules of each language, already read
for _l in RULES:
    main.reset()
    main.eval(tokens(start(_l)))
    read[_l] = main.save_state()


def on_processors(prompt, lang):                           # call it with main_lock
    global now_in
    if now_in != lang:
        main.load_state(read[lang])
        now_in = lang
    return main.create_completion(tokens(prompt + "<|channel>thought\n<channel|>"), max_tokens=90, temperature=0.6, top_p=0.9, stop=["<turn|>"])["choices"][0]["text"]


@spaces.GPU(duration=6)
def on_card(prompt):
    x = tok(prompt, return_tensors="pt", add_special_tokens=False).input_ids.to("cuda")
    with torch.inference_mode():
        out = llm.generate(input_ids=x, attention_mask=torch.ones_like(x), max_new_tokens=90, do_sample=True, temperature=0.6, top_p=0.9)
    return tok.decode(out[0, x.shape[1]:], skip_special_tokens=True)


def think(rules, talk):
    lang = next(k for k, v in RULES.items() if rules.startswith(v))
    mine = lambda t: t.replace("<", "").replace(">", "").replace("|", "")       # a visitor can't write the marks that separate the speakers
    prompt = start(lang) + rules[len(RULES[lang]) + 1 :] + "<turn|>\n" + "".join(f"<|turn>{who}\n{mine(t)}<turn|>\n" for who, t in talk) + "<|turn>model\n"
    t = time.time()
    if not main_lock.acquire(blocking=False):
        try:
            return on_card(prompt), f"card {time.time() - t:.1f} s"
        except Exception:                                 # this visitor's free seconds are used up, or no card is free: wait for our turn
            main_lock.acquire()
    try:
        return re.sub(r"^.*<channel\|>", "", on_processors(prompt, lang), flags=re.S), f"{CPUS} processors {time.time() - t:.1f} s"
    finally:
        main_lock.release()
