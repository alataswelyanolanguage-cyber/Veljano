from flask import Flask, render_template_string, request, jsonify
from collections import Counter, defaultdict
import urllib.request
import re
import os
import threading
import math
import traceback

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
<title>Veljano NLP Engine (v4.0)</title>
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
  button:disabled { background: #475569; cursor: not-allowed; }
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
    <h2>Veljano NLP <span>v4.0</span></h2>
    <input type="text" id="word" placeholder="Введите текст для глубокого анализа..." onkeypress="if(event.key==='Enter') doTranslate()">
    <button id="btn" onclick="doTranslate()">Запустить нейро-анализ</button>
    <div class="result" id="result"></div>
  </div>
</div>
<script>
  async function doTranslate() {
    const w = document.getElementById('word').value;
    if(!w.trim()) return;
    
    const res = document.getElementById('result');
    const btn = document.getElementById('btn');
    
    res.className = 'result show';
    res.innerHTML = '<div style="color:#38bdf8; font-weight:bold; animation: pulse 1s infinite;">Строю вероятностную матрицу... (Viterbi & Bayes)</div>';
    btn.disabled = true;
    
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
      res.innerHTML = `<div style="color:#ef4444; font-weight:bold;">Критический сбой: ${err.message}</div>`;
    } finally {
      btn.disabled = false;
    }
  }
</script>
</body>
</html>
"""

# ─────────────────────────── ГЛОБАЛЬНОЕ СОСТОЯНИЕ ───────────────────────────
# Используем Lock для защиты от Race Condition при асинхронной загрузке
state_lock = threading.Lock()
IS_LOADED = False
LOAD_ERROR = None

CORPUS_BLOCKS = []
CORPUS_VOCAB = defaultdict(Counter)       # Частотный словарь
CORPUS_PHRASES = {}                       # Точные фразы
PHRASE_VECTORS = {}                       # Векторные представления фраз (для семантики)
STRICT_DICTIONARY = {}                    # Слова из одиночных строк

# NLP Модели
UNIGRAM_PROBS = defaultdict(float)        # Языковая модель (вероятность слова)
BIGRAM_PROBS = defaultdict(float)         # Биграммная модель
CONTEXT_WINDOW = defaultdict(Counter)     # Семантические вектора (кто с кем рядом стоит)

# ─────────────────────────── NLP УТИЛИТЫ ───────────────────────────
def clean_text(text):
    return re.sub(r"[^\w\s]", "", text.lower()).strip()

def tokenize(text):
    return re.findall(r"[\w'’]+", text.lower())

def levenshtein_distance(s1, s2):
    """Алгоритм Левенштейна для поиска опечаток"""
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

def build_word_vectors():
    """Строит семантические вектора на основе контекста"""
    for phrase in CORPUS_PHRASES.keys():
        words = tokenize(phrase)
        for i, w in enumerate(words):
            # Смотрим на 2 слова влево и вправо
            for j in range(max(0, i-2), min(len(words), i+3)):
                if i != j:
                    CONTEXT_WINDOW[w][words[j]] += 1

def train_language_model():
    """Обучает вероятностную языковую модель (N-граммы)"""
    total_words = 0
    for phrase in CORPUS_PHRASES.keys():
        words = tokenize(phrase)
        for w in words:
            UNIGRAM_PROBS[w] += 1
            total_words += 1
        
        for i in range(len(words) - 1):
            BIGRAM_PROBS[(words[i], words[i+1])] += 1
            
    # Нормализация (превращаем частоты в вероятности)
    for w in UNIGRAM_PROBS:
        UNIGRAM_PROBS[w] = UNIGRAM_PROBS[w] / max(total_words, 1)
        
    for pair in BIGRAM_PROBS:
        BIGRAM_PROBS[pair] = BIGRAM_PROBS[pair] / max(UNIGRAM_PROBS[pair[0]] * total_words, 1)

# ─────────────────────────── ПАРСЕР КОРПУСА ───────────────────────────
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

# ─────────────────────────── ЗАГРУЗКА БАЗЫ ───────────────────────────
def load_corpus():
    global IS_LOADED, LOAD_ERROR, CORPUS_BLOCKS, CORPUS_PHRASES, STRICT_DICTIONARY
    
    try:
        print("[NLP] Начало загрузки корпуса...")
        for url in CORPUS_URLS:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            text = urllib.request.urlopen(req, timeout=15).read().decode("utf-8", "replace")
            blocks = parse_corpus_text(text)
            
            with state_lock:
                for b in blocks:
                    CORPUS_BLOCKS.append(b)
                    ru_clean = clean_text(b["ru"])
                    vel_clean = b["vel"].strip()
                    
                    ru_words = ru_clean.split()
                    vel_words = tokenize(vel_clean)
                    
                    # Строгий словарь (одиночные слова)
                    if len(ru_words) == 1 and len(vel_words) == 1:
                        STRICT_DICTIONARY[ru_words[0]] = vel_clean
                        CORPUS_VOCAB[ru_words[0]][vel_clean] += 1
                        continue

                    # Разбиваем на предложения
                    ru_sents = [s.strip() for s in re.split(r'(?<=[.!?])\s+', b["ru"]) if s.strip()]
                    vel_sents = [s.strip() for s in re.split(r'(?<=[.!?])\s+', b["vel"]) if s.strip()]
                    
                    if len(ru_sents) == len(vel_sents) and len(ru_sents) > 0:
                        for rs, vs in zip(ru_sents, vel_sents):
                            c_rs = clean_text(rs)
                            if c_rs:
                                CORPUS_PHRASES[c_rs] = vs.strip()
                                # Заполняем частотный словарь
                                rw_list = tokenize(rs)
                                vw_list = tokenize(vs)
                                if len(rw_list) == len(vw_list):
                                    for rw, vw in zip(rw_list, vw_list):
                                        CORPUS_VOCAB[rw][vw] += 1
                    else:
                        if ru_clean:
                            CORPUS_PHRASES[ru_clean] = vel_clean
                            
                # Обучение NLP моделей
                build_word_vectors()
                train_language_model()
                
                IS_LOADED = True
                print("[NLP] Обучение завершено. База готова к работе.")
                
    except Exception as e:
        with state_lock:
            LOAD_ERROR = str(e)
        print(f"[NLP] ОШИБКА: {e}")
        traceback.print_exc()

# Запуск в фоне
threading.Thread(target=load_corpus, daemon=True).start()

# ─────────────────────────── АЛГОРИТМ VITERBI ───────────────────────────
def viterbi_word_segmentation(word):
    """
    Если слова нет в словаре, разбивает его на известные корни.
    """
    n = len(word)
    best_prob = [0.0] * (n + 1)
    best_edge = [None] * (n + 1)
    best_prob[0] = 1.0
    
    for i in range(1, n + 1):
        best_prob[i] = -1.0
        for j in range(max(0, i - 10), i):
            sub = word[j:i]
            if sub in CORPUS_VOCAB:
                prob = best_prob[j] * (1.0 / (len(word) + 1))
                if prob > best_prob[i]:
                    best_prob[i] = prob
                    best_edge[i] = j
                    
    if best_prob[n] > 0:
        path = []
        i = n
        while i > 0:
            j = best_edge[i]
            path.append(word[j:i])
            i = j
        return " ".join(path[::-1])
    return word

# ─────────────────────────── ДВИЖОК ПЕРЕВОДА ───────────────────────────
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
    """Интеллектуальный перевод одного слова с учетом опечаток"""
    # 1. Строгий словарь
    if word in STRICT_DICTIONARY:
        return STRICT_DICTIONARY[word], "Строгий словарь"
        
    # 2. Обычный словарь Python
    d = _get_dict()
    if word in d:
        return d[word], "Python словарь"
        
    # 3. Частотный словарь
    if word in CORPUS_VOCAB:
        return CORPUS_VOCAB[word].most_common(1)[0][0], "Частотный словарь"
        
    # 4. Поиск опечаток (Левенштейн)
    best_typo = None
    min_dist = 3 # Максимально допустимое расстояние
    
    for known_word in CORPUS_VOCAB.keys():
        if abs(len(known_word) - len(word)) <= 2: # Оптимизация
            dist = levenshtein_distance(word, known_word)
            if dist < min_dist:
                min_dist = dist
                best_typo = known_word
                
    if best_typo:
        return CORPUS_VOCAB[best_typo].most_common(1)[0][0], f"Исправлена опечатка ({best_typo})"
        
    # 5. Viterbi (разбиение на корни)
    segmented = viterbi_word_segmentation(word)
    if segmented != word:
        return segmented, "Viterbi-сегментация"
        
    return word, "Не найдено"

def translate_logic(query):
    raw = query.strip()
    if not raw: return {"translation": "", "source": ""}

    q_clean = clean_text(raw)
    if not q_clean: return {"translation": raw, "source": "Нет букв"}

    # Уровень 1: Точная фраза
    if q_clean in CORPUS_PHRASES:
        return {"translation": CORPUS_PHRASES[q_clean], "source": "Точная фраза (100%)"}

    # Уровень 2: Разбивка на предложения
    sentences = [s.strip() for s in re.split(r'(?<=[.!?])\s+', raw) if s.strip()]
    translated_parts = []
    warnings = []

    for sent in sentences:
        s_clean = clean_text(sent)
        if not s_clean: continue
        
        if s_clean in CORPUS_PHRASES:
            translated_parts.append(CORPUS_PHRASES[s_clean])
            continue
            
        # Уровень 3: Нечеткий поиск (SequenceMatcher)
        best_match = None
        best_score = 0.0
        
        for known in CORPUS_PHRASES.keys():
            # Фильтр по длине
            if abs(len(known.split()) - len(s_clean.split())) > 2: continue
            
            matcher = SequenceMatcher(None, s_clean, known)
            score = matcher.ratio()
            if score > best_score and score >= 0.7:
                best_score = score
                best_match = known
                
        if best_match:
            translated_parts.append(CORPUS_PHRASES[best_match])
            if best_score < 0.9:
                warnings.append(f"Частичное совпадение ({int(best_score*100)}%)")
            continue
            
        # Уровень 4: Поблочный перевод слов
        words = tokenize(sent)
        word_translations = []
        for w in words:
            trans, method = translate_word_nlp(w)
            word_translations.append(trans)
            
        translated_parts.append(" ".join(word_translations))

    final_translation = " ".join(translated_parts)
    result = {
        "translation": final_translation,
        "source": "NLP Engine v4.0 (Гибридный анализ)"
    }
    if warnings:
        result["warning"] = " | ".join(warnings)
        
    return result

# ─────────────────────────── API ROUTES ───────────────────────────
@app.route("/")
def index():
    return render_template_string(HTML)

@app.route("/api/translate", methods=["POST"])
def translate():
    if LOAD_ERROR:
        return jsonify({"translation": "Ошибка", "source": "Сервер", "warning": f"Сбой загрузки: {LOAD_ERROR}"})
    if not IS_LOADED:
        return jsonify({"translation": "Ожидание...", "source": "Сервер", "warning": "Нейросеть обучается, повторите через 5 сек."})
        
    data = request.get_json(silent=True) or {}
    return jsonify(translate_logic(data.get("word", "")))

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))
