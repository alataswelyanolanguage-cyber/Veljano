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
<title>Нейро-переводчик Veljano AI (TM Engine)</title>
<style>
  * { box-sizing: border-box; }
  body { font-family: -apple-system, BlinkMacSystemFont, sans-serif; background: linear-gradient(135deg, #0f172a, #1e1b4b); min-height: 100vh; display: flex; justify-content: center; padding: 20px; margin: 0; color: #e2e8f0;}
  .wrap { width: 100%; max-width: 600px; }
  .card { background: #1e293b; padding: 25px; border-radius: 15px; box-shadow: 0 10px 30px rgba(0,0,0,0.5); border: 1px solid #334155; }
  input { width: 100%; padding: 14px; margin-bottom: 15px; background: #0f172a; border: 2px solid #334155; border-radius: 10px; font-size: 16px; color: #fff; outline: none; }
  input:focus { border-color: #38bdf8; }
  button { width: 100%; padding: 14px; background: #38bdf8; color: #0f172a; border: none; border-radius: 10px; cursor: pointer; font-size: 16px; font-weight: bold; margin-bottom: 10px; transition: 0.2s;}
  button:hover { background: #0ea5e9; }
  .result { margin-top: 15px; padding: 15px; background: #0f172a; border-radius: 10px; display: none; line-height: 1.5; border: 1px solid #334155;}
  .result.show { display: block; }
  .word { font-size: 22px; font-weight: bold; color: #38bdf8; white-space: pre-wrap; margin-bottom: 5px;}
  .warning { color: #fbbf24; font-size: 13px; font-weight: bold; margin-top: 8px; padding: 8px; background: rgba(251, 191, 36, 0.1); border-left: 4px solid #fbbf24; border-radius: 4px;}
  .source { font-size: 12px; color: #94a3b8; margin-top: 5px; font-family: monospace;}
</style>
</head>
<body>
<div class="wrap">
  <div class="card">
    <h2 style="margin-top:0; color:#38bdf8;">Veljano TM Engine</h2>
    <input type="text" id="word" placeholder="Введите текст..." onkeypress="if(event.key==='Enter') doTranslate()">
    <button onclick="doTranslate()">Анализировать</button>
    <div class="result" id="result"></div>
  </div>
</div>
<script>
  async function doTranslate() {
    const w = document.getElementById('word').value;
    if(!w.trim()) return;
    const res = document.getElementById('result');
    res.className = 'result show';
    res.innerHTML = 'Анализ базы...';
    
    try {
      const r = await fetch('/api/translate', {
        method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({word: w})
      });
      if (!r.ok) throw new Error('Ошибка сервера');
      
      const d = await r.json();
      let html = `<div class="word">${d.translation}</div>`;
      if (d.warning) html += `<div class="warning">⚠️ ${d.warning}</div>`;
      html += `<div class="source">Источник: ${d.source}</div>`;
      res.innerHTML = html;
    } catch (err) {
      res.innerHTML = `<div style="color:#ef4444;">Сбой: ${err.message}</div>`;
    }
  }
</script>
</body>
</html>
"""

# ─────────────────────────── БАЗА ЗНАНИЙ ───────────────────────────
CORPUS_PHRASES = {}         # {clean_ru: vel_raw} 100% точные фразы
STRICT_DICTIONARY = {}      # {clean_word: vel_word} 100% слова
WORD_ALIGNMENT = defaultdict(Counter) # {ru_word: Counter(vel_word)} - для позиционного анализа
CONTEXT_MEMORY = defaultdict(Counter) # {ru_word + left + right: Counter(vel_word)} - для обучения

def clean_text(text):
    text = text.lower().replace('ё', 'е')
    return re.sub(r"[^\w\s]", "", text).strip()

def tokenize(text):
    return re.findall(r"[\w'’]+", text.lower())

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

def load_and_learn():
    """Предварительное обучение базы знаний (Pre-training)"""
    print("[TM] Запуск обучения...")
    for url in CORPUS_URLS:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            text = urllib.request.urlopen(req, timeout=15).read().decode("utf-8", "replace")
            blocks = parse_corpus_text(text)
            
            for b in blocks:
                ru_clean = clean_text(b["ru"])
                vel_raw = b["vel"].strip()
                
                # 1. Сохраняем точные фразы
                if ru_clean:
                    CORPUS_PHRASES[ru_clean] = vel_raw
                
                ru_words = tokenize(b["ru"])
                vel_words = tokenize(b["vel"])
                
                # 2. Запоминаем одиночные слова
                if len(ru_words) == 1 and len(vel_words) == 1:
                    STRICT_DICTIONARY[ru_words[0]] = vel_raw
                    continue
                    
                # 3. Позиционный анализ и запоминание контекста (Пункт 2 твоего запроса)
                if len(ru_words) == len(vel_words):
                    for i, (rw, vw) in enumerate(zip(ru_words, vel_words)):
                        WORD_ALIGNMENT[rw][vw] += 1
                        
                        # Запоминаем соседей (слово + левый сосед + правый сосед)
                        left = ru_words[i-1] if i > 0 else ""
                        right = ru_words[i+1] if i < len(ru_words)-1 else ""
                        context_key = f"{rw}|{left}|{right}"
                        CONTEXT_MEMORY[context_key][vw] += 1
                        
            print("[TM] Обучение завершено. База готова.")
            return True
        except Exception as e:
            print(f"[TM] ОШИБКА: {e}")
    return False

IS_LOADED = load_and_learn()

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

def translate_word_smart(word, left_word="", right_word=""):
    """Умный перевод слова с учетом контекста (Пункт 2)"""
    # 1. Точный словарь
    if word in STRICT_DICTIONARY: return STRICT_DICTIONARY[word]
    if word in _get_dict(): return _get_dict()[word]
    
    # 2. Контекстный поиск (ищем именно этот контекст)
    context_key = f"{word}|{left_word}|{right_word}"
    if context_key in CONTEXT_MEMORY:
        return CONTEXT_MEMORY[context_key].most_common(1)[0][0]
        
    # 3. Позиционный поиск (самый частый вариант)
    if word in WORD_ALIGNMENT:
        return WORD_ALIGNMENT[word].most_common(1)[0][0]
        
    return word

def split_and_translate(words):
    """
    Пункт 3: Динамическое программирование.
    Разбивает фразу на 2, 3, 4 части и ищет совпадения.
    """
    n = len(words)
    
    # Пробуем найти от 1 до n частей
    for k in range(1, n + 1):
        # Генерируем все возможные комбинации разбиения (упрощенно - по 1 слову, 
        # но здесь мы пробуем сначала длинные куски)
        
        # Простая эвристика: пробуем найти самую длинную фразу от начала
        for length in range(min(4, n), 0, -1):
            chunk = " ".join(words[:length])
            if chunk in CORPUS_PHRASES:
                return chunk, length
                
    return None, 0

def translate_logic(query):
    raw = query.strip()
    if not raw: return {"translation": "", "source": ""}

    q_clean = clean_text(raw)
    if not q_clean: return {"translation": raw, "source": "Нет букв"}

    # ── ПУНКТ 1: 100% ТОЧНАЯ ФРАЗА ──
    if q_clean in CORPUS_PHRASES:
        return {"translation": CORPUS_PHRASES[q_clean], "source": "100% Точная фраза"}

    # ── ПУНКТ 3: РАЗБИЕНИЕ И СБОРКА ──
    # Если фразы нет, пытаемся найти самые длинные куски из базы
    words = tokenize(raw)
    result_parts = []
    i = 0
    
    while i < len(words):
        matched_length = 0
        matched_translation = ""
        
        # Ищем самый длинный кусок (до 4 слов), который есть в базе
        for length in range(min(4, len(words) - i), 0, -1):
            chunk = " ".join(words[i:i+length])
            if chunk in CORPUS_PHRASES:
                matched_length = length
                matched_translation = CORPUS_PHRASES[chunk]
                break
                
        if matched_length > 0:
            result_parts.append(matched_translation)
            i += matched_length
        else:
            # Если куска нет, переводим слово с учетом контекста (Пункт 2)
            left_w = words[i-1] if i > 0 else ""
            right_w = words[i+1] if i < len(words)-1 else ""
            result_parts.append(translate_word_smart(words[i], left_w, right_w))
            i += 1

    final_translation = " ".join(result_parts)
    
    return {
        "translation": final_translation,
        "source": "Динамическая сборка (TM Engine)",
        "warning": "Фраза собрана по кускам, так как точного совпадения нет."
    }

@app.route("/")
def index():
    return render_template_string(HTML)

@app.route("/api/translate", methods=["POST"])
def translate():
    if not IS_LOADED:
        return jsonify({"translation": "Ошибка", "source": "Сервер", "warning": "База не загрузилась."})
    data = request.get_json(silent=True) or {}
    return jsonify(translate_logic(data.get("word", "")))

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))
