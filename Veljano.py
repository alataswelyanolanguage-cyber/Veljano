from flask import Flask, render_template_string, request, jsonify
from difflib import get_close_matches
from collections import Counter, defaultdict
import urllib.request
import re
import os

from dictionary import DICTIONARY

app = Flask(__name__)
FUZZY_CUTOFF = 0.6

# Ссылка на твой файл с текстами
CORPUS_URLS = [
    "https://raw.githubusercontent.com/alataswelyanolanguage-cyber/Veljano/master/Textvel.txt",
]

HTML = r"""
<!DOCTYPE html>
<html lang="ru">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Переводчик Veljano AI</title>
<style>
  * { box-sizing: border-box; }
  body { font-family: -apple-system, BlinkMacSystemFont, sans-serif; background: linear-gradient(135deg, #667eea, #764ba2); min-height: 100vh; display: flex; justify-content: center; padding: 20px; margin: 0; }
  .wrap { width: 100%; max-width: 600px; }
  .tabs { display: flex; gap: 10px; margin-bottom: 10px; }
  .tab { flex: 1; padding: 10px; background: rgba(255,255,255,0.3); color: #fff; text-align: center; border-radius: 10px; cursor: pointer; font-weight: bold; }
  .tab.active { background: #fff; color: #764ba2; }
  .card { background: #fff; padding: 25px; border-radius: 15px; box-shadow: 0 10px 30px rgba(0,0,0,0.2); }
  input { width: 100%; padding: 14px; margin-bottom: 15px; border: 2px solid #e0e0e0; border-radius: 10px; font-size: 16px; outline: none; }
  input:focus { border-color: #667eea; }
  button { width: 100%; padding: 14px; background: linear-gradient(135deg, #667eea, #764ba2); color: #fff; border: none; border-radius: 10px; cursor: pointer; font-size: 16px; font-weight: bold; margin-bottom: 10px; }
  .result { margin-top: 15px; padding: 15px; background: #f7f8ff; border-radius: 10px; display: none; line-height: 1.5; }
  .result.show { display: block; }
  .word { font-size: 24px; font-weight: bold; color: #764ba2; }
  .source { font-size: 12px; color: #888; margin-top: 5px; font-style: italic; }
  pre { background: #222; color: #eee; padding: 10px; border-radius: 8px; overflow-x: auto; font-size: 12px; }
  .hidden { display: none; }
</style>
</head>
<body>
<div class="wrap">
  <div class="tabs">
    <div class="tab active" onclick="switchTab(0)">Переводчик</div>
    <div class="tab" onclick="switchTab(1)">Загрузка текстов</div>
  </div>
  <div class="card" id="tab0">
    <h2 style="margin-top:0; color:#333;">Нейро-переводчик</h2>
    <input type="text" id="word" placeholder="Введите слово или фразу..." onkeypress="if(event.key==='Enter') doTranslate()">
    <button onclick="doTranslate()">Перевести</button>
    <div class="result" id="result"></div>
  </div>
  <div class="card hidden" id="tab1">
    <h2 style="margin-top:0; color:#333;">База знаний</h2>
    <p style="color:#666; font-size:14px;">Загрузите тексты, чтобы переводчик стал умнее.</p>
    <button onclick="loadCorpus()">1. Скачать тексты</button>
    <button onclick="runAnalysis()">2. Показать статистику</button>
    <div id="status" style="margin:10px 0; font-size:14px; color:#333;"></div>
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
    if(!w.trim()) return;
    const res = document.getElementById('result');
    res.className = 'result show';
    res.innerHTML = 'Думаю...';
    const r = await fetch('/api/translate', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({word:w})});
    const d = await r.json();
    if (d.mode === 'single') {
      res.innerHTML = `<div class="word">${d.translation}</div>
                       <div class="source">Источник: ${d.source}</div>`;
    } else {
      res.innerHTML = `<div class="word">${d.translation}</div>
                       <div class="source">Источник: ${d.source}</div>`;
    }
  }
  async function loadCorpus() {
    document.getElementById('status').innerText = 'Загрузка...';
    const r = await fetch('/api/corpus/load', {method:'POST'});
    const d = await r.json();
    document.getElementById('status').innerText = `Успешно! Файлов: ${d.files_loaded}, Блоков: ${d.blocks}`;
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

# --- БАЗА ЗНАНИЙ ---
CORPUS_BLOCKS = []
# Словарь, построенный из текстов: {русское_слово: Counter({вэльянское_слово: частота})}
CORPUS_VOCAB = defaultdict(Counter)
# Словарь целых фраз: {"я иду в дом": "Ï gwi im djomöj"}
CORPUS_PHRASES = {}

def parse_corpus_text(text):
    blocks = []
    positions = [(m.group(1), m.start(), m.end()) for m in re.finditer(r"^\s*(\d+)\)\s*$", text, re.MULTILINE)]
    for idx, (num, _start, body_start) in enumerate(positions):
        body_end = positions[idx + 1][1] if idx + 1 < len(positions) else len(text)
        body = text[body_start:body_end]
        block = {"ru": "", "vel": ""}
        for line in body.splitlines():
            m = re.match(r"^\s*(ru|vel|engl|eng|en)\s*:\s*(.*)$", line, re.IGNORECASE)
            if not m: continue
            key = m.group(1).lower()
            if key in ("engl", "eng", "en"): key = "eng"
            if key == "ru": block["ru"] = m.group(2).strip()
            if key == "vel": block["vel"] = m.group(2).strip()
        if block["ru"] and block["vel"]:
            blocks.append(block)
    return blocks

def load_corpus():
    global CORPUS_BLOCKS, CORPUS_VOCAB, CORPUS_PHRASES
    CORPUS_BLOCKS, CORPUS_VOCAB, CORPUS_PHRASES = [], defaultdict(Counter), {}
    loaded = 0
    for url in CORPUS_URLS:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            text = urllib.request.urlopen(req, timeout=15).read().decode("utf-8", "replace")
            blocks = parse_corpus_text(text)
            loaded += 1
            for b in blocks:
                CORPUS_BLOCKS.append(b)
                ru_clean = re.sub(r"[^\w\s]", "", b["ru"].lower()).strip()
                vel_clean = b["vel"].strip()
                
                # Сохраняем целые фразы
                if ru_clean:
                    CORPUS_PHRASES[ru_clean] = vel_clean
                
                # Сопоставляем слова
                ru_words = ru_clean.split()
                vel_words = vel_clean.split()
                if len(ru_words) == len(vel_words):
                    for rw, vw in zip(ru_words, vel_words):
                        CORPUS_VOCAB[rw][vw] += 1
        except Exception as e:
            print("Ошибка загрузки:", e)
    return loaded, len(CORPUS_BLOCKS)

# --- ПЕРЕВОДЧИК ---
def translate_logic(query):
    q = query.strip().lower()
    q_clean = re.sub(r"[^\w\s]", "", q).strip()
    
    # 1. Проверка целой фразы
    if q_clean in CORPUS_PHRASES:
        return {"translation": CORPUS_PHRASES[q_clean], "source": "База текстов (точная фраза)"}

    words = q.split()
    
    # 2. Одно слово
    if len(words) == 1:
        w = words[0]
        w_clean = re.sub(r"[^\w\s]", "", w)
        # Ищем в словаре
        if w_clean in DICTIONARY:
            return {"translation": DICTIONARY[w_clean]["translation"], "source": "Словарь (dictionary.py)"}
        # Ищем в текстах
        if w_clean in CORPUS_VOCAB:
            best = CORPUS_VOCAB[w_clean].most_common(1)[0][0]
            return {"translation": best, "source": "Тексты (самое частое совпадение)"}
        return {"translation": "Не найдено", "source": "Нет данных"}

    # 3. Фраза (смешанный анализ)
    translated_words = []
    for w in words:
        w_clean = re.sub(r"[^\w\s]", "", w)
        if not w_clean: continue
        
        # Сначала словарь
        if w_clean in DICTIONARY:
            translated_words.append(DICTIONARY[w_clean]["translation"])
        # Потом тексты (частотность)
        elif w_clean in CORPUS_VOCAB:
            best = CORPUS_VOCAB[w_clean].most_common(1)[0][0]
            translated_words.append(best)
        else:
            translated_words.append(w_clean)
            
    return {"translation": " ".join(translated_words), "source": "Смешанный анализ (Словарь + Частотность текстов)"}


@app.route("/")
def index():
    return render_template_string(HTML)

@app.route("/api/translate", methods=["POST"])
def translate():
    data = request.get_json(silent=True) or {}
    query = data.get("word", "")
    if not query: return jsonify({"translation": "", "source": ""})
    return jsonify(translate_logic(query))

@app.route("/api/corpus/load", methods=["POST"])
def corpus_load():
    loaded, blocks = load_corpus()
    return jsonify({"files_loaded": loaded, "blocks": blocks})

@app.route("/api/corpus/analyze", methods=["POST"])
def corpus_analyze():
    if not CORPUS_BLOCKS: return jsonify({"ok": False, "error": "Сначала загрузите тексты"})
    report = f"--- СТАТИСТИКА ---\nБлоков: {len(CORPUS_BLOCKS)}\n\n"
    report += "--- ИЗУЧЕННЫЕ СЛОВА ---\n"
    for ru_word, vel_counter in list(CORPUS_VOCAB.items())[:20]:
        best_vel = vel_counter.most_common(1)[0][0]
        report += f"{ru_word} -> {best_vel}\n"
    return jsonify({"ok": True, "report": report})

if __name__ == "__main__":
    # Автоматически загружаем тексты при старте сервера
    load_corpus() 
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))
