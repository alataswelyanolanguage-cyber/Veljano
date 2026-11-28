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
    <h2 style="margin-top:0; color:#333;">Нейро-переводчик PRO</h2>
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
CORPUS_VOCAB = defaultdict(Counter)       # Частотный словарь
CORPUS_PHRASES = {}                       # Точные фразы (с пунктуацией)
STRICT_DICTIONARY = {}                    # Строгие одиночные слова
CORPUS_BIGRAMS = defaultdict(Counter)     # Связки из 2-х слов (для умной сборки)

def clean_text(text):
    # Очищаем только для поиска ключей, сохраняя пунктуацию для вывода
    return re.sub(r"[^\w\s]", "", text.lower()).strip()

def tokenize_with_punct(text):
    # Разбиваем на слова и знаки препинания отдельно
    return re.findall(r"[\w'’]+|[^\w\s]", text.lower())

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
    print("[NLP] Загрузка базы...")
    for url in CORPUS_URLS:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            text = urllib.request.urlopen(req, timeout=15).read().decode("utf-8", "replace")
            blocks = parse_corpus_text(text)
            
            for b in blocks:
                ru_clean = clean_text(b["ru"])
                vel_raw = b["vel"].strip()
                
                ru_words = ru_clean.split()
                vel_words = re.findall(r"[\w'’]+", vel_raw.lower())
                
                # 1. Строгий словарь (одиночные слова)
                if len(ru_words) == 1 and len(vel_words) == 1:
                    STRICT_DICTIONARY[ru_words[0]] = vel_raw
                    CORPUS_VOCAB[ru_words[0]][vel_raw] += 1
                    continue

                # 2. Точные фразы (с сохранением оригинальной пунктуации)
                if ru_clean:
                    CORPUS_PHRASES[ru_clean] = vel_raw
                
                # 3. Разбиение на слова для частотного словаря
                if len(ru_words) == len(vel_words):
                    for rw, vw in zip(ru_words, vel_words):
                        CORPUS_VOCAB[rw][vw] += 1
                        
                    # 4. Биграммы (связки из 2 слов)
                    for i in range(len(ru_words) - 1):
                        ru_bg = (ru_words[i], ru_words[i+1])
                        vel_bg = f"{vel_words[i]} {vel_words[i+1]}"
                        CORPUS_BIGRAMS[ru_bg][vel_bg] += 1
                        
            print("[NLP] База успешно загружена!")
            return True
        except Exception as e:
            print(f"[NLP] ОШИБКА: {e}")
    return False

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

def translate_word(word):
    if word in STRICT_DICTIONARY: return STRICT_DICTIONARY[word]
    if word in _get_dict(): return _get_dict()[word]
    if word in CORPUS_VOCAB: return CORPUS_VOCAB[word].most_common(1)[0][0]
    
    # Морфология: ищем однокоренные слова (первые 3 буквы)
    if len(word) > 3:
        for known in CORPUS_VOCAB.keys():
            if known.startswith(word[:3]):
                return CORPUS_VOCAB[known].most_common(1)[0][0]
                
    return word

def format_with_punctuation(ru_text, translated_words):
    """Умная расстановка знаков препинания"""
    ru_tokens = tokenize_with_punct(ru_text)
    v_translated = list(translated_words)
    
    result = []
    v_idx = 0
    
    for token in ru_tokens:
        if re.match(r"[\w'’]+", token):
            if v_idx < len(v_translated):
                result.append(v_translated[v_idx])
                v_idx += 1
            else:
                result.append(token)
        else:
            # Знак препинания приклеиваем к предыдущему слову
            if result:
                result[-1] += token
            else:
                result.append(token)
                
    return " ".join(result)

def translate_logic(query):
    raw = query.strip()
    if not raw: return {"translation": "", "source": ""}

    q_clean = clean_text(raw)
    if not q_clean: return {"translation": raw, "source": "Нет букв"}

    # 1. Поиск точной фразы целиком
    if q_clean in CORPUS_PHRASES:
        # Если пользователь ввел с точкой/вопросом, а в базе их нет - вернем как в базе
        return {"translation": CORPUS_PHRASES[q_clean], "source": "Точная фраза"}

    # 2. Разбиваем на предложения для поблочного анализа
    sentences = [s.strip() for s in re.split(r'(?<=[.!?])\s+', raw) if s.strip()]
    translated_parts = []
    used_bigrams = False

    for sent in sentences:
        s_clean = clean_text(sent)
        
        # А. Точное совпадение предложения
        if s_clean in CORPUS_PHRASES:
            translated_parts.append(CORPUS_PHRASES[s_clean])
            continue
            
        # Б. Нечеткий поиск (Fuzzy)
        best_match = None
        best_score = 0.0
        for known in CORPUS_PHRASES.keys():
            if abs(len(known.split()) - len(s_clean.split())) > 1: continue
            score = SequenceMatcher(None, s_clean, known).ratio()
            if score > best_score and score >= 0.85: # Порог 85%
                best_score = score
                best_match = known
                
        if best_match:
            translated_parts.append(CORPUS_PHRASES[best_match])
            continue
            
        # В. СБОРКА ИЗ БИГРАММ И СЛОВ (если точного нет)
        ru_words = s_clean.split()
        sent_translation = []
        i = 0
        while i < len(ru_words):
            # Пробуем биграмму (2 слова)
            if i + 1 < len(ru_words):
                bg = (ru_words[i], ru_words[i+1])
                if bg in CORPUS_BIGRAMS:
                    sent_translation.append(CORPUS_BIGRAMS[bg].most_common(1)[0][0])
                    i += 2
                    used_bigrams = True
                    continue
            
            # Если биграммы нет, переводим одно слово
            sent_translation.append(translate_word(ru_words[i]))
            i += 1
            
        # Расставляем знаки препинания
        final_sent = format_with_punctuation(sent, sent_translation)
        translated_parts.append(final_sent)

    result = {
        "translation": " ".join(translated_parts),
        "source": "NLP Анализ (Сборка + Морфология)" if used_bigrams else "NLP Анализ (Пословный)"
    }
    return result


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
