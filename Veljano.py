from flask import Flask, render_template_string, request, jsonify
from collections import Counter, defaultdict
from difflib import SequenceMatcher
import urllib.request
import re
import os

app = Flask(__name__)

CORPUS_URLS = [
    "https://raw.githubusercontent.com/alataswelyanolanguage-cyber/Veljano/master/Textvel.txt",
]

HTML = r"""
<!DOCTYPE html>
<html lang="ru">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Veljano NLP Engine (v4.1)</title>
<style>
  * { box-sizing: border-box; }
  body { font-family: 'Inter', -apple-system, sans-serif; background: #0f172a; min-height: 100vh; display: flex; justify-content: center; padding: 20px; margin: 0; color: #f8fafc;}
  .wrap { width: 100%; max-width: 650px; }
  .card { background: #1e293b; padding: 30px; border-radius: 16px; box-shadow: 0 20px 25px -5px rgba(0, 0, 0, 0.5); border: 1px solid #334155; }
  h2 { margin-top: 0; font-weight: 800; font-size: 24px; color: #38bdf8; display: flex; align-items: center; gap: 10px;}
  h2 span { font-size: 12px; background: #38bdf8; color: #000; padding: 4px 8px; border-radius: 4px; font-weight: 900; letter-spacing: 1px;}
  input { width: 100%; padding: 16px; margin-bottom: 20px; background: #0f172a; border: 2px solid #334155; border-radius: 10px; font-size: 16px; color: #fff; outline: none; transition: 0.3s; }
  input:focus { border-color: #38bdf8; box-shadow: 0 0 0 3px rgba(56, 189, 248, 0.2); }
  button { width: 100%; padding: 16px; background: #38bdf8; color: #0f172a; border: none; border-radius: 10px; cursor: pointer; font-size: 16px; font-weight: 800; transition: 0.2s; }
  button:hover { background: #0ea5e9; }
  .result { margin-top: 20px; padding: 20px; background: #0f172a; border-radius: 10px; display: none; border: 1px solid #334155; line-height: 1.6; }
  .result.show { display: block; }
  .word { font-size: 24px; font-weight: 700; color: #e2e8f0; white-space: pre-wrap; margin-bottom: 12px; line-height: 1.4; }
  .warning { color: #fbbf24; font-size: 13px; font-weight: 600; margin-top: 12px; padding: 12px; background: rgba(251, 191, 36, 0.1); border-left: 4px solid #fbbf24; border-radius: 4px;}
  .source { font-size: 12px; color: #94a3b8; margin-top: 12px; font-family: monospace; background: #1e293b; padding: 8px; border-radius: 4px; display: inline-block;}
</style>
</head>
<body>
<div class="wrap">
  <div class="card">
    <h2>Veljano NLP <span>v4.1</span></h2>
    <input type="text" id="word" placeholder="Введите текст для перевода..." onkeypress="if(event.key==='Enter') doTranslate()">
    <button onclick="doTranslate()">Перевести</button>
    <div class="result" id="result"></div>
  </div>
</div>
<script>
  async function doTranslate() {
    const w = document.getElementById('word').value;
    if(!w.trim()) return;
    
    const res = document.getElementById('result');
    res.className = 'result show';
    res.innerHTML = '<div style="color:#38bdf8; font-weight:bold;">Анализ...</div>';
    
    try {
      const r = await fetch('/api/translate', {
        method: 'POST', 
        headers: {'Content-Type': 'application/json'}, 
        body: JSON.stringify({word: w})
      });
      if (!r.ok) throw new Error('HTTP Error: ' + r.status);
      
      const d = await r.json();
      
      let html = `<div class="word">${d.translation}</div>`;
      if (d.warning) html += `<div class="warning">⚠️ ${d.warning}</div>`;
      html += `<div class="source">${d.source}</div>`;
      
      res.innerHTML = html;
    } catch (err) {
      res.innerHTML = `<div style="color:#ef4444; font-weight:bold;">Ошибка: ${err.message}</div>`;
    }
  }
</script>
</body>
</html>
"""

# ─────────────────────────── БАЗА ЗНАНИЙ ───────────────────────────
CORPUS_VOCAB = defaultdict(Counter)
CORPUS_PHRASES = {}
STRICT_DICTIONARY = {}

def clean_text(text):
    return re.sub(r"[^\w\s]", "", text.lower()).strip()

def tokenize(text):
    return re.findall(r"[\w'’]+", text.lower())

def levenshtein_distance(s1, s2):
    """Быстрый поиск опечаток"""
    if len(s1) < len(s2): return levenshtein_distance(s2, s1)
    if len(s2) == 0: return len(s1)
    previous_row = range(len(s2) + 1)
    for i, c1 in enumerate(s1):
        current_row = [i + 1]
        for j, c2 in enumerate(s2):
            insertions = previous_row[j + 1] + 1
            deletions = current_row[j] + 1
            substitutions = previous_row[j] + (c1 != c2)
            current_row.append(min(insertions, deletions, substitutions))
        previous_row = current_row
    return previous_row[-1]

def parse_corpus_text(text):
    blocks = []
    positions = [(m.group(1), m.start(), m.end()) for m in re.finditer(r"^\s*(\d+)\)\s*$", text, re.MULTILINE)]
    for idx, (_num, _start, body_start) in enumerate(positions):
        body_end = positions[idx + 1][1] if idx + 1 < len(positions) else len(text)
        body = text[body_start:body_end]
        block = {"ru": "", "vel": ""}
        for line in body.splitlines():
            m = re.match(r"^\s*(ru|vel)\s*:\s*(.*)$", line, re.IGNORECASE)
            if not m: continue
            key = m.group(1).lower()
            if key == "ru": block["ru"] = m.group(2).strip()
            if key == "vel": block["vel"] = m.group(2).strip()
        if block["ru"] and block["vel"]:
            blocks.append(block)
    return blocks

def load_corpus_sync():
    """СИНХРОННАЯ загрузка. Выполняется 1 раз при старте сервера."""
    print("[NLP] Загрузка базы знаний...")
    for url in CORPUS_URLS:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            text = urllib.request.urlopen(req, timeout=15).read().decode("utf-8", "replace")
            blocks = parse_corpus_text(text)
            
            for b in blocks:
                ru_clean = clean_text(b["ru"])
                vel_clean = b["vel"].strip()
                
                ru_words = ru_clean.split()
                vel_words = tokenize(vel_clean)
                
                # Строгий словарь (одиночные слова)
                if len(ru_words) == 1 and len(vel_words) == 1:
                    STRICT_DICTIONARY[ru_words[0]] = vel_clean
                    CORPUS_VOCAB[ru_words[0]][vel_clean] += 1
                    continue

                # Предложения
                ru_sents = [s.strip() for s in re.split(r'(?<=[.!?])\s+', b["ru"]) if s.strip()]
                vel_sents = [s.strip() for s in re.split(r'(?<=[.!?])\s+', b["vel"]) if s.strip()]
                
                if len(ru_sents) == len(vel_sents) and len(ru_sents) > 0:
                    for rs, vs in zip(ru_sents, vel_sents):
                        c_rs = clean_text(rs)
                        if c_rs:
                            CORPUS_PHRASES[c_rs] = vs.strip()
                            rw_list = tokenize(rs)
                            vw_list = tokenize(vs)
                            if len(rw_list) == len(vw_list):
                                for rw, vw in zip(rw_list, vw_list):
                                    CORPUS_VOCAB[rw][vw] += 1
                else:
                    if ru_clean:
                        CORPUS_PHRASES[ru_clean] = vel_clean
            print("[NLP] База успешно загружена!")
            return True
        except Exception as e:
            print(f"[NLP] ОШИБКА ЗАГРУЗКИ: {e}")
    return False

# Загружаем СИНХРОННО (без потоков), чтобы Render не убил процесс
IS_LOADED = load_corpus_sync()


# ─────────────────────────── ЛОГИКА ПЕРЕВОДА ───────────────────────────
_DICT_CACHE = None

def _get_dict():
    global _DICT_CACHE
    if _DICT_CACHE is None:
        try:
            from dictionary import DICTIONARY
            _DICT_CACHE = {}
            for k, v in DICTIONARY.items():
                _DICT_CACHE[clean_text(k)] = v.get("translation", str(v)) if isinstance(v, dict) else str(v)
        except Exception:
            _DICT_CACHE = {}
    return _DICT_CACHE

def translate_word_nlp(word):
    if word in STRICT_DICTIONARY:
        return STRICT_DICTIONARY[word], "Строгий словарь"
        
    d = _get_dict()
    if word in d:
        return d[word], "Словарь Python"
        
    if word in CORPUS_VOCAB:
        return CORPUS_VOCAB[word].most_common(1)[0][0], "Частотный словарь"
        
    # Поиск опечаток (Левенштейн) - только если слово длиннее 3 символов
    if len(word) > 3:
        best_typo = None
        min_dist = 2 # Допускаем 1 ошибку
        for known_word in CORPUS_VOCAB.keys():
            if abs(len(known_word) - len(word)) <= 1:
                dist = levenshtein_distance(word, known_word)
                if dist < min_dist:
                    min_dist = dist
                    best_typo = known_word
                    
        if best_typo:
            return CORPUS_VOCAB[best_typo].most_common(1)[0][0], f"Исправлена опечатка ('{best_typo}')"
            
    return word, "Не найдено"

def translate_logic(query):
    raw = query.strip()
    if not raw: return {"translation": "", "source": ""}

    q_clean = clean_text(raw)
    if not q_clean: return {"translation": raw, "source": "Нет букв"}

    if q_clean in CORPUS_PHRASES:
        return {"translation": CORPUS_PHRASES[q_clean], "source": "Точная фраза (100%)"}

    sentences = [s.strip() for s in re.split(r'(?<=[.!?])\s+', raw) if s.strip()]
    translated_parts = []
    warnings = []

    for sent in sentences:
        s_clean = clean_text(sent)
        if not s_clean: continue
        
        if s_clean in CORPUS_PHRASES:
            translated_parts.append(CORPUS_PHRASES[s_clean])
            continue
            
        # Нечеткий поиск
        best_match = None
        best_score = 0.0
        
        for known in CORPUS_PHRASES.keys():
            if abs(len(known.split()) - len(s_clean.split())) > 1: continue
            
            score = SequenceMatcher(None, s_clean, known).ratio()
            if score > best_score and score >= 0.8: # Подняли порог до 0.8 для точности
                best_score = score
                best_match = known
                
        if best_match:
            translated_parts.append(CORPUS_PHRASES[best_match])
            if best_score < 0.95:
                warnings.append(f"Частичное совпадение ({int(best_score*100)}%)")
            continue
            
        # Поблочный перевод
        words = tokenize(sent)
        word_translations = []
        for w in words:
            trans, method = translate_word_nlp(w)
            word_translations.append(trans)
            
        translated_parts.append(" ".join(word_translations))

    result = {
        "translation": " ".join(translated_parts),
        "source": "NLP Engine v4.1 (Гибрид)"
    }
    if warnings:
        result["warning"] = " | ".join(warnings)
        
    return result


@app.route("/")
def index():
    return render_template_string(HTML)

@app.route("/api/translate", methods=["POST"])
def translate():
    if not IS_LOADED:
        return jsonify({"translation": "Ошибка", "source": "Сервер", "warning": "Не удалось скачать базу текстов. Проверьте ссылку в коде."})
        
    data = request.get_json(silent=True) or {}
    return jsonify(translate_logic(data.get("word", "")))

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))
