from flask import Flask, render_template_string, request, jsonify
from difflib import get_close_matches
from collections import Counter, defaultdict
from urllib.request import urlopen, Request
import re
import os

from dictionary import DICTIONARY

app = Flask(__name__)
FUZZY_CUTOFF = 0.6

# Ваша ссылка на файл с текстом
CORPUS_URLS = [
    "https://raw.githubusercontent.com/alataswelyanolanguage-cyber/Veljano/master/Textvel.txt",
]

HTML = r"""
<!DOCTYPE html>
<html lang="ru">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Veljano</title>
<style>
  body { font-family: sans-serif; background: #667eea; padding: 20px; display: flex; justify-content: center; }
  .wrap { width: 100%; max-width: 600px; }
  .tabs { display: flex; gap: 10px; margin-bottom: 10px; }
  .tab { flex: 1; padding: 10px; background: #fff5; color: #fff; text-align: center; border-radius: 10px; cursor: pointer; }
  .tab.active { background: #fff; color: #667eea; font-weight: bold; }
  .card { background: #fff; padding: 20px; border-radius: 15px; }
  input { width: 100%; padding: 10px; margin-bottom: 10px; border: 1px solid #ccc; border-radius: 8px; box-sizing: border-box; }
  button { width: 100%; padding: 10px; background: #667eea; color: #fff; border: none; border-radius: 8px; cursor: pointer; margin-bottom: 10px; }
  .result { margin-top: 10px; padding: 10px; background: #f0f0ff; border-radius: 8px; display: none; }
  .result.show { display: block; }
  pre { background: #222; color: #eee; padding: 10px; border-radius: 8px; overflow-x: auto; font-size: 12px; }
  .hidden { display: none; }
</style>
</head>
<body>
<div class="wrap">
  <div class="tabs">
    <div class="tab active" onclick="switchTab(0)">Переводчик</div>
    <div class="tab" onclick="switchTab(1)">Анализ файла</div>
  </div>
  <div class="card" id="tab0">
    <input type="text" id="word" placeholder="Введите слово...">
    <button onclick="doTranslate()">Перевести</button>
    <div class="result" id="result"></div>
  </div>
  <div class="card hidden" id="tab1">
    <button onclick="loadCorpus()">1. Загрузить текст</button>
    <button onclick="runAnalysis()">2. Показать анализ</button>
    <div id="status" style="margin-bottom:10px; font-size:14px;"></div>
    <pre class="hidden" id="report"></pre>
  </div>
</div>
<script>
  function switchTab(i) {
    document.querySelectorAll('.tab').forEach((t, idx) => t.classList.toggle('active', i === idx));
    document.getElementById('tab0').classList.toggle('hidden', i !== 0);
    document.getElementById('tab1').classList.toggle('hidden', i !== 1);
  }
  async function doTranslate() {
    const w = document.getElementById('word').value;
    const r = await fetch('/api/translate', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({word:w})});
    const d = await r.json();
    const res = document.getElementById('result');
    res.className = 'result show';
    res.innerHTML = d.found ? `<b>${d.translation || d.parts.map(p=>p.translation).join(' ')}</b>` : 'Не найдено';
  }
  async function loadCorpus() {
    document.getElementById('status').innerText = 'Загрузка...';
    const r = await fetch('/api/corpus/load', {method:'POST'});
    const d = await r.json();
    document.getElementById('status').innerText = `Файлов: ${d.files_loaded}, Блоков: ${d.blocks}`;
  }
  async function runAnalysis() {
    document.getElementById('status').innerText = 'Анализ...';
    const r = await fetch('/api/corpus/analyze', {method:'POST'});
    const d = await r.json();
    if (!d.ok) { document.getElementById('status').innerText = d.error; return; }
    document.getElementById('status').innerText = 'Готово';
    const rep = document.getElementById('report');
    rep.innerText = d.report;
    rep.classList.remove('hidden');
  }
</script>
</body>
</html>
"""

def as_text(value):
    if isinstance(value, (list, tuple)):
        return " / ".join(str(x) for x in value)
    return str(value)

NORM_DICT = {}
for key, entry in DICTIONARY.items():
    norm = " ".join(key.strip().lower().split())
    if norm:
        NORM_DICT[norm] = (key, entry)

ALL_KEYS = list(NORM_DICT.keys())
REVERSE_INDEX = {}
for norm_key, (orig_key, entry) in NORM_DICT.items():
    if " " not in norm_key:
        t = as_text(entry.get("translation", "")).strip().lower()
        if t:
            REVERSE_INDEX.setdefault(t, orig_key)

ALL_TRANSLATIONS = list(REVERSE_INDEX.keys())
PHRASE_INDEX = {}
REVERSE_PHRASE = {}
for norm_key, (orig_key, entry) in NORM_DICT.items():
    if " " in norm_key:
        PHRASE_INDEX[norm_key] = orig_key
        t = as_text(entry.get("translation", "")).strip().lower()
        if t:
            REVERSE_PHRASE.setdefault(t, orig_key)

TOKEN_RE = re.compile(r"[\w'’\-]+|[^\w\s]", re.UNICODE)

def is_punct(token):
    return not re.search(r"[\w'’\-]", token, re.UNICODE)

def entry_part(entry, reverse, corrected_from=None, corrected_to=None):
    return {
        "found": True, "reverse": reverse,
        "translation": as_text(entry["translation"]),
        "pronunciation": entry.get("pronunciation", ""),
        "corrected_from": corrected_from, "corrected_to": corrected_to,
    }

def single_entry(word):
    if word in NORM_DICT:
        return entry_part(NORM_DICT[word][1], False), True
    if word in REVERSE_INDEX:
        return entry_part(DICTIONARY[REVERSE_INDEX[word]], True), True
    m = get_close_matches(word, ALL_KEYS, n=1, cutoff=FUZZY_CUTOFF)
    if m:
        return entry_part(NORM_DICT[m[0]][1], False, corrected_from=word, corrected_to=m[0]), False
    return None, False

def translate_phrase(word):
    tokens = TOKEN_RE.findall(word)
    parts = []
    for t in tokens:
        if is_punct(t):
            parts.append({"token": t, "found": True, "punct": True, "translation": t, "pronunciation": ""})
        else:
            found, _ = single_entry(t.lower())
            if found:
                parts.append({"token": t, **found})
            else:
                parts.append({"token": t, "found": False, "punct": False, "translation": "", "pronunciation": ""})
    return {"found": all(p["found"] for p in parts), "mode": "phrase", "parts": parts}

# Парсер файла
BLOCK_RE = re.compile(r"^\s*(\d+)\)\s*$", re.MULTILINE)
FIELD_RE = re.compile(r"^\s*(ru|vel|engl|eng|en)\s*:\s*(.*)$", re.IGNORECASE)

def parse_corpus_text(text):
    blocks = []
    positions = [(m.group(1), m.start(), m.end()) for m in BLOCK_RE.finditer(text)]
    for idx, (num, _start, body_start) in enumerate(positions):
        body_end = positions[idx + 1][1] if idx + 1 < len(positions) else len(text)
        body = text[body_start:body_end]
        block = {"id": int(num), "ru": "", "vel": "", "eng": ""}
        for line in body.splitlines():
            m = FIELD_RE.match(line)
            if not m: continue
            key = m.group(1).lower()
            if key in ("engl", "eng", "en"): key = "eng"
            if key in ("ru", "vel", "eng"):
                block[key] = (block[key] + " " + m.group(2).strip()).strip()
        if block["ru"] or block["vel"]:
            blocks.append(block)
    return blocks

def fetch_url(url):
    req = Request(url, headers={"User-Agent": "Bot/1.0"})
    with urlopen(req, timeout=20) as r:
        return r.read().decode("utf-8", errors="replace")

CORPUS = {"blocks": [], "files_loaded": 0}

def load_corpus():
    all_blocks, loaded = [], 0
    for url in CORPUS_URLS:
        try:
            text = fetch_url(url)
            blocks = parse_corpus_text(text)
            all_blocks.extend(blocks)
            loaded += 1
        except Exception:
            pass
    CORPUS["blocks"] = all_blocks
    CORPUS["files_loaded"] = loaded
    return loaded, len(all_blocks)

def analyze_corpus():
    blocks = CORPUS["blocks"]
    if not blocks: return None
    ru_freq, vel_freq = Counter(), Counter()
    cooccur = Counter()
    for b in blocks:
        ru_words = [w.lower() for w in re.findall(r"[\w'’\-]+", b["ru"])]
        vel_words = [w.lower() for w in re.findall(r"[\w'’\-]+", b["vel"])]
        ru_freq.update(ru_words)
        vel_freq.update(vel_words)
        for rw in set(ru_words):
            for vw in set(vel_words):
                cooccur[(rw, vw)] += 1
    ru_to_vel = defaultdict(Counter)
    for (rw, vw), cnt in cooccur.items():
        ru_to_vel[rw][vw] = cnt
    return {
        "blocks": len(blocks),
        "ru_freq": ru_freq.most_common(15),
        "vel_freq": vel_freq.most_common(15),
        "ru_best_vel": {rw: c.most_common(1)[0][0] for rw, c in ru_to_vel.items()},
        "phrases": blocks[:20]
    }

def format_report(res):
    lines = [f"Блоков: {res['blocks']}", "\n--- ЧАСТОТА RU ---"]
    for w, c in res["ru_freq"]: lines.append(f"{w}: {c}")
    lines.append("\n--- ЧАСТОТА VEL ---")
    for w, c in res["vel_freq"]: lines.append(f"{w}: {c}")
    lines.append("\n--- СВЯЗИ СЛОВ ---")
    for rw, vw in res["ru_best_vel"].items(): lines.append(f"{rw} -> {vw}")
    lines.append("\n--- ФРАЗЫ ---")
    for p in res["phrases"]:
        lines.append(f"RU: {p['ru']}")
        lines.append(f"VEL: {p['vel']}\n")
    return "\n".join(lines)

@app.route("/")
def index():
    return render_template_string(HTML)

@app.route("/api/translate", methods=["POST"])
def translate():
    data = request.get_json(silent=True) or {}
    word = (data.get("word") or "").strip().lower()
    if not word: return jsonify({"found": False})
    if len(TOKEN_RE.findall(word)) > 1:
        return jsonify(translate_phrase(word))
    found, _ = single_entry(word)
    if found: return jsonify({"mode": "single", **found})
    return jsonify({"found": False, "mode": "single", "word": word})

@app.route("/api/corpus/load", methods=["POST"])
def corpus_load():
    loaded, blocks = load_corpus()
    return jsonify({"files_loaded": loaded, "blocks": blocks})

@app.route("/api/corpus/analyze", methods=["POST"])
def corpus_analyze():
    res = analyze_corpus()
    if not res: return jsonify({"ok": False, "error": "Корпус пуст"})
    return jsonify({"ok": True, "report": format_report(res)})

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))
