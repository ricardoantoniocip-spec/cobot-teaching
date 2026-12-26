"""Kimmy's words: Google's Gemma 4 (Apache 2.0) with his rules of conversation."""
import os, threading, time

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
# While it writes, four processors stay free for his voice.
# use_mmap=False keeps all of it in memory; otherwise parts were dropped in a quiet spell and the next answer took 15 seconds.
main = Llama(hf_hub_download("google/gemma-4-26B-A4B-it-qat-q4_0-gguf", "gemma-4-26B_q4_0-it.gguf"), n_ctx=2048, n_batch=512, n_threads=max(2, min(CPUS, 16) - 4), n_threads_batch=min(CPUS, 16), use_mmap=False, verbose=False)
main_lock = threading.Lock()
MODEL = "google/gemma-4-E4B-it"
tok = AutoTokenizer.from_pretrained(MODEL)
llm = AutoModelForImageTextToText.from_pretrained(MODEL, dtype=torch.bfloat16).to("cuda").eval()

start = lambda lang: "<bos><|turn>system\n" + RULES[lang] + "\n"
tokens = lambda text: main.tokenize(text.encode(), add_bos=False, special=True)
read, took = {}, {}                                         # the rules of each language, already read
for _l in RULES:
    main.reset()
    main.eval(tokens(start(_l)))
    read[_l] = main.save_state()


def on_processors(prompt, lang):                           # word by word; call it with main_lock
    t = time.time()
    main.load_state(read[lang])                           # every time: this model can't forget the end of a talk, and would read all his rules again
    took["rules"], first = time.time() - t, True
    for part in main.create_completion(tokens(prompt + "<|channel>thought\n<channel|>"), max_tokens=90, temperature=0.6, top_p=0.9, stop=["<turn|>"], stream=True):
        if first:
            took["first word"], first = time.time() - t, False
        yield part["choices"][0]["text"]


for _ in on_processors(start("en") + "<turn|>\n<|turn>user\nHello<turn|>\n<|turn>model\n", "en"):       # the first answer is a slow one: have it now, before anyone waits for it
    pass


@spaces.GPU(duration=6)
def on_card(prompt):
    x = tok(prompt, return_tensors="pt", add_special_tokens=False).input_ids.to("cuda")
    with torch.inference_mode():
        out = llm.generate(input_ids=x, attention_mask=torch.ones_like(x), max_new_tokens=90, do_sample=True, temperature=0.6, top_p=0.9)
    return tok.decode(out[0, x.shape[1]:], skip_special_tokens=True)


def think(rules, talk):
    """His answer, in pieces as it is made."""
    lang = next(k for k, v in RULES.items() if rules.startswith(v))
    mine = lambda t: t.replace("<", "").replace(">", "").replace("|", "")       # a visitor can't write the marks that separate the speakers
    prompt = start(lang) + rules[len(RULES[lang]) + 1 :] + "<turn|>\n" + "".join(f"<|turn>{who}\n{mine(t)}<turn|>\n" for who, t in talk) + "<|turn>model\n"
    if not main_lock.acquire(blocking=False):
        try:
            yield on_card(prompt)
            return
        except Exception:                                 # this visitor's free seconds are used up, or no card is free: wait for our turn
            main_lock.acquire()
    try:
        yield from on_processors(prompt, lang)
    finally:
        main_lock.release()
