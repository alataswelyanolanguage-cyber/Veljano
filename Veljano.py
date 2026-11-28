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
<title>Нейро-переводчик Veljano AI</title>
<style>
  * { box-sizing: border-box; }
  body { font-family: -apple-system, BlinkMacSystemFont, sans-serif; background: linear-gradient(135deg, #667eea, #764ba2); min-height: 100vh; display: flex; justify-content: center; padding: 20px; margin: 0; }
  .wrap { width: 100%; max-width: 600px; }
  .card { background: #fff; padding: 25px; border-radius: 15px; box-shadow: 0 10px 30px rgba(0,0,0,0.2); }
  input { width: 100%; padding: 14px; margin-bottom: 15px; border: 2px solid #e0e0e0; border-radius: 10px; font-size: 16px; outline: none; }
  input:focus { border-color: #667eea; }
  button { width: 100%; padding: 14px; background: linear-gradient(135deg, #667eea, #764ba2); color: #fff; border: none; border-radius: 10px; cursor: pointer; font-size: 16px; font-weight: bold; margin-bottom: 10px; }
  .result { margin-top: 15px; padding: 15px; background: #f7f8ff; border-radius: 10px; display: none; line-height: 1.5; }
  .result.show { display: block; }
  .word { font-size: 22px; font-weight: bold; color: #764ba2; white-space: pre-wrap; margin-bottom: 5px;}
  .warning { color: #d97706; font-size: 13px; font-weight: bold; margin-top: 8px; padding: 8px; background: #fffbeb; border-left: 4px solid #d97706; border-radius: 4px;}
  .source { font-size: 12px; color: #888; margin-top: 5px; font-style: italic; }
</style>
</head>
<body>
<div class="wrap">
  <div class="card">
    <h2 style="margin-top:0; color:#333;">Нейро-переводчик</h2>
    <!-- Исправленный текст-заглушка -->
    <input type="text" id="word" placeholder="Введите слово или фразу..." onkeypress="if(event.key==='Enter') doTranslate()">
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
    res.innerHTML = 'Думаю...';
    
    try {
      const r = await fetch('/api/translate', {
        method: 'POST', 
        headers: {'Content-Type': 'application/json'}, 
        body: JSON.stringify({word: w})
      });
      if (!r.ok) throw new Error('Ошибка сервера: ' + r.status);
      
      const d = await r.json();
      
      let html = `<div class="word">${d.translation}</div>`;
      if (d.warning) {
          html += `<div class="warning">⚠️ ${d.warning}</div>`;
      }
      html += `<div class="source">Источник: ${d.source}</div>`;
      
      res.innerHTML = html;
    } catch (err) {
      res.innerHTML = `<div style="color:red; font-weight:bold;">Сбой: ${err.message}</div>`;
    }
  }
</script>
</body>
</html>
"""

# ─────────────────────────── БАЗА ЗНАНИЙ ───────────────────────────
CORPUS_VOCAB = defaultdict(Counter)       # Частотный словарь (все слова)
CORPUS_PHRASES = {}                       # Точные фразы
STRICT_DICTIONARY = {}                    # Строгие одиночные слова

def clean_text(text):
    return re.sub(r"[^\w\s]", "", text.lower()).strip()

def tokenize(text):
    return re.findall(r"[\w'’]+", text.lower())

def levenshtein_distance(s1, s2):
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
    """Мгновенная синхронная загрузка при старте сервера"""
    print("[NLP] Начинаю загрузку базы...")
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
                
                # Строгий словарь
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

# Загружаем синхронно при старте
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
        
    # Поиск опечаток
    if len(word) > 3:
        best_typo = None
        min_dist = 2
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
            if score > best_score and score >= 0.8:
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
        "source": "NLP Гибридный анализ"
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
        return jsonify({"translation": "Ошибка", "source": "Сервер", "warning": "Не удалось загрузить базу текстов."})
        
    data = request.get_json(silent=True) or {}
    return jsonify(translate_logic(data.get("word", "")))

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))
