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
<title>Нейро-переводчик Veljano AI (Line-Match)</title>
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
    <h2 style="margin-top:0; color:#333;">Нейро-переводчик (Line-Match)</h2>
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
    res.innerHTML = 'Анализ...';
    
    try {
      const r = await fetch('/api/translate', {
        method: 'POST', 
        headers: {'Content-Type': 'application/json'}, 
        body: JSON.stringify({word: w})
      });
      if (!r.ok) throw new Error('Ошибка сервера: ' + r.status);
      
      const d = await r.json();
      let html = `<div class="word">${d.translation}</div>`;
      if (d.warning) html += `<div class="warning">⚠️ ${d.warning}</div>`;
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
CORPUS_PHRASES = {}                       # Точные предложения
STRICT_DICTIONARY = {}                    # Одиночные слова
WORD_ALIGNMENT = defaultdict(Counter)     # {ru_word: Counter(vel_word)} - позиции
CONTEXT_MEMORY = defaultdict(Counter)     # {ru_word|left|right: Counter(vel_word)} - контекст

def clean_text(text):
    text = text.lower().replace('ё', 'е')
    return re.sub(r"[^\w\s]", "", text).strip()

def tokenize(text):
    return re.findall(r"[\w'’]+", text.lower())

def parse_corpus_text(text):
    """Извлекает блоки, сохраняя структуру строк"""
    blocks = []
    # Ищем номера блоков (1), 2) и т.д.)
    positions = [(m.group(1), m.start(), m.end()) for m in re.finditer(r"^\s*(\d+)\)\s*$", text, re.MULTILINE)]
    for idx, (_num, _start, body_start) in enumerate(positions):
        body_end = positions[idx + 1][1] if idx + 1 < len(positions) else len(text)
        body = text[body_start:body_end]
        
        # Собираем многострочные тексты
        ru_lines = []
        vel_lines = []
        
        current_target = None
        for line in body.splitlines():
            m = re.match(r"^\s*(ru|vel)\s*:\s*(.*)$", line, re.IGNORECASE)
            if m:
                key = m.group(1).lower()
                content = m.group(2).strip()
                if key == "ru":
                    current_target = ru_lines
                    current_target.append(content)
                elif key == "vel":
                    current_target = vel_lines
                    current_target.append(content)
            elif current_target is not None and line.strip():
                # Если это продолжение строки (без ru:/vel:), добавляем к текущему блоку
                current_target.append(line.strip())
                
        blocks.append({"ru_lines": ru_lines, "vel_lines": vel_lines})
    return blocks

def load_corpus_line_by_line():
    print("[Line-Match] Загрузка базы...")
    for url in CORPUS_URLS:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            text = urllib.request.urlopen(req, timeout=15).read().decode("utf-8", "replace")
            blocks = parse_corpus_text(text)
            
            for block in blocks:
                ru_lines = block["ru_lines"]
                vel_lines = block["vel_lines"]
                
                # ЖЕСТКОЕ ВЫРАВНИВАНИЕ: Берем строку 1 из ru и строку 1 из vel
                for ru_line, vel_line in zip(ru_lines, vel_lines):
                    
                    # Разбиваем каждую строку на предложения
                    ru_sents = [s.strip() for s in re.split(r'(?<=[.!?])\s+', ru_line) if s.strip()]
                    vel_sents = [s.strip() for s in re.split(r'(?<=[.!?])\s+', vel_line) if s.strip()]
                    
                    # Если предложений поровну, сохраняем их как точные фразы
                    if len(ru_sents) == len(vel_sents):
                        for r_sent, v_sent in zip(ru_sents, vel_sents):
                            c_r = clean_text(r_sent)
                            if c_r:
                                CORPUS_PHRASES[c_r] = v_sent
                                
                                # Позиционный и контекстный анализ
                                r_words = tokenize(r_sent)
                                v_words = tokenize(v_sent)
                                
                                # Если кол-во слов совпадает (1=1, 2=2)
                                if len(r_words) == len(v_words):
                                    for i, (rw, vw) in enumerate(zip(r_words, v_words)):
                                        # Одиночные слова
                                        if len(r_words) == 1:
                                            STRICT_DICTIONARY[rw] = v_sent
                                            
                                        # Позиции
                                        WORD_ALIGNMENT[rw][vw] += 1
                                        
                                        # Контекст
                                        left = r_words[i-1] if i > 0 else ""
                                        right = r_words[i+1] if i < len(r_words)-1 else ""
                                        CONTEXT_MEMORY[f"{rw}|{left}|{right}"][vw] += 1
                    else:
                        # Если предложений не поровну, сохраняем всю строку целиком
                        c_r = clean_text(ru_line)
                        if c_r:
                            CORPUS_PHRASES[c_r] = vel_line
                            
            print(f"[Line-Match] Обучение завершено. Фраз: {len(CORPUS_PHRASES)}")
            return True
        except Exception as e:
            print(f"[Line-Match] ОШИБКА: {e}")
    return False

IS_LOADED = load_corpus_line_by_line()

# ─────────────────────────── ПЕРЕВОД ───────────────────────────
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
    # 1. Строгий словарь (одиночные слова)
    if word in STRICT_DICTIONARY: return STRICT_DICTIONARY[word]
    # 2. Словарь Python
    if word in _get_dict(): return _get_dict()[word]
    
    # 3. Контекстный поиск
    ctx_key = f"{word}|{left_word}|{right_word}"
    if ctx_key in CONTEXT_MEMORY:
        return CONTEXT_MEMORY[ctx_key].most_common(1)[0][0]
        
    # 4. Позиционный поиск (самый частый)
    if word in WORD_ALIGNMENT:
        return WORD_ALIGNMENT[word].most_common(1)[0][0]
        
    return word

def translate_logic(query):
    raw = query.strip()
    if not raw: return {"translation": "", "source": ""}

    q_clean = clean_text(raw)
    if not q_clean: return {"translation": raw, "source": "Нет букв"}

    # 1. ТОЧНАЯ ФРАЗА
    if q_clean in CORPUS_PHRASES:
        return {"translation": CORPUS_PHRASES[q_clean], "source": "100% Точная фраза"}

    # 2. ДИНАМИЧЕСКАЯ СБОРКА ИЗ КУСКОВ (Если точной фразы нет)
    words = tokenize(raw)
    result_parts = []
    i = 0
    
    while i < len(words):
        matched = False
        # Ищем самый длинный кусок (до 4 слов), который есть в базе
        for length in range(min(4, len(words) - i), 0, -1):
            chunk = " ".join(words[i:i+length])
            if chunk in CORPUS_PHRASES:
                result_parts.append(CORPUS_PHRASES[chunk])
                i += length
                matched = True
                break
                
        if not matched:
            # Если куска нет, переводим слово с контекстом
            left_w = words[i-1] if i > 0 else ""
            right_w = words[i+1] if i < len(words)-1 else ""
            result_parts.append(translate_word_smart(words[i], left_w, right_w))
            i += 1

    return {
        "translation": " ".join(result_parts),
        "source": "Сборка из строк (Line-Match)",
        "warning": "Фраза собрана по кускам."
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
