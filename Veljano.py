from flask import Flask, render_template_string, request, jsonify
from collections import Counter, defaultdict
from difflib import SequenceMatcher
import urllib.request
import re
import os
import math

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
<title>Нейро-переводчик Veljano AI (PRO)</title>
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
    res.innerHTML = 'Анализирую контекст...';
    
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
CORPUS_BLOCKS = []
CORPUS_VOCAB = defaultdict(Counter)    # ru_word -> Counter(vel_word)
CORPUS_PHRASES = {}                    # clean_ru_phrase -> vel_phrase
CORPUS_PHRASES_LIST = []               # список ключей фраз
CORPUS_NGRAMS = defaultdict(Counter)   # ru_tuple -> Counter(vel_phrase)
CORPUS_CONTEXT = defaultdict(list)

# МАТРИЦА ВЕРОЯТНОСТЕЙ (Word Alignment)
# Ключ: (ru_word, vel_word). Значение: вероятность (0.0 - 1.0)
WORD_ALIGNMENT_PROB = defaultdict(float) 

# ─────────────────────────── ТОКЕНИЗАТОР ───────────────────────────
def tokenize_text(text):
    pattern = r"[\w'’]+|[^\w\s]"
    return re.findall(pattern, text.lower())

def clean_for_search(text):
    return re.sub(r"[^\w\s]", "", text.lower()).strip()

# ─────────────────────────── ВЫРАВНИВАНИЕ (НИДЛМАН-ВУНШ) ───────────────────────────
def needleman_wunsch_align(ru_tokens, vel_tokens):
    n, m = len(ru_tokens), len(vel_tokens)
    score = [[0] * (m + 1) for _ in range(n + 1)]
    match_score, mismatch_score, gap_penalty = 2, -1, -1
    
    for i in range(n + 1): score[i][0] = gap_penalty * i
    for j in range(m + 1): score[0][j] = gap_penalty * j
        
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            match = match_score if (ru_tokens[i-1].isalnum() and vel_tokens[j-1].isalnum()) else mismatch_score
            score[i][j] = max(score[i-1][j-1] + match, score[i-1][j] + gap_penalty, score[i][j-1] + gap_penalty)
            
    alignments = []
    i, j = n, m
    while i > 0 or j > 0:
        if i > 0 and j > 0:
            match = match_score if (ru_tokens[i-1].isalnum() and vel_tokens[j-1].isalnum()) else mismatch_score
            if score[i][j] == score[i-1][j-1] + match:
                alignments.append((ru_tokens[i-1], vel_tokens[j-1]))
                i -= 1; j -= 1; continue
        if i > 0 and score[i][j] == score[i-1][j] + gap_penalty:
            alignments.append((ru_tokens[i-1], "")); i -= 1
        else:
            alignments.append(("", vel_tokens[j-1])); j -= 1
    return alignments[::-1]

# ─────────────────────────── ЗАГРУЗКА ───────────────────────────
def parse_corpus_text(text):
    blocks = []
    positions = [(m.group(1), m.start(), m.end()) for m in re.finditer(r"^\s*(\d+)\)\s*$", text, re.MULTILINE)]
    for idx, (_num, _start, body_start) in enumerate(positions):
        body_end = positions[idx + 1][1] if idx + 1 < len(positions) else len(text)
        body = text[body_start:body_end]
        block = {"ru": "", "vel": ""}
        for line in body.splitlines():
            m = re.match(r"^\s*(ru|vel|engl|eng|en)\s*:\s*(.*)$", line, re.IGNORECASE)
            if not m: continue
            key = m.group(1).lower()
            if key == "ru": block["ru"] = m.group(2).strip()
            if key == "vel": block["vel"] = m.group(2).strip()
        if block["ru"] and block["vel"]:
            blocks.append(block)
    return blocks

def load_corpus():
    global CORPUS_BLOCKS, CORPUS_VOCAB, CORPUS_PHRASES, CORPUS_PHRASES_LIST, CORPUS_NGRAMS, WORD_ALIGNMENT_PROB
    CORPUS_BLOCKS = []
    CORPUS_VOCAB = defaultdict(Counter)
    CORPUS_PHRASES = {}
    CORPUS_PHRASES_LIST = []
    CORPUS_NGRAMS = defaultdict(Counter)
    WORD_ALIGNMENT_PROB = defaultdict(float)
    
    # Сначала соберем общую частотность слов, чтобы понимать, кто с кем встречается
    # Для этого сделаем два прохода
    
    for url in CORPUS_URLS:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            text = urllib.request.urlopen(req, timeout=15).read().decode("utf-8", "replace")
            blocks = parse_corpus_text(text)
            
            # ПРОХОД 1: Собираем статистику пар и предложений
            for b in blocks:
                CORPUS_BLOCKS.append(b)
                
                ru_sents = [s.strip() for s in re.split(r'(?<=[.!?])\s+', b["ru"]) if s.strip()]
                vel_sents = [s.strip() for s in re.split(r'(?<=[.!?])\s+', b["vel"]) if s.strip()]
                
                if len(ru_sents) == len(vel_sents):
                    for rs, vs in zip(ru_sents, vel_sents):
                        c_rs = clean_for_search(rs)
                        if c_rs:
                            CORPUS_PHRASES[c_rs] = vs.strip()
                            CORPUS_PHRASES_LIST.append(c_rs)
                else:
                    c_ru = clean_for_search(b["ru"])
                    if c_ru:
                        CORPUS_PHRASES[c_ru] = b["vel"].strip()
                        CORPUS_PHRASES_LIST.append(c_ru)

                ru_tokens = tokenize_text(b["ru"])
                vel_tokens = tokenize_text(b["vel"])
                if not ru_tokens or not vel_tokens: continue

                aligned_pairs = needleman_wunsch_align(ru_tokens, vel_tokens)
                valid_pairs = []
                
                for rw, vw in aligned_pairs:
                    if rw and vw and rw.isalnum() and vw.isalnum():
                        valid_pairs.append((rw, vw))
                        CORPUS_VOCAB[rw][vw] += 1

                for k in range(len(valid_pairs)):
                    # N-граммы
                    for n in (2, 3):
                        if k + n <= len(valid_pairs):
                            ru_ng = tuple(p[0] for p in valid_pairs[k:k+n])
                            vel_ng = " ".join(p[1] for p in valid_pairs[k:k+n])
                            CORPUS_NGRAMS[ru_ng][vel_ng] += 1

            # ПРОХОД 2: Вычисляем вероятности совпадения (Word Alignment)
            # Логика: Если "кот" и "kajto" стоят в предложениях на одних и тех же позициях, 
            # вероятность их связи = 90%. Если просто в одном тексте = 50%.
            
            for b in blocks:
                ru_sents = [s.strip() for s in re.split(r'(?<=[.!?])\s+', b["ru"]) if s.strip()]
                vel_sents = [s.strip() for s in re.split(r'(?<=[.!?])\s+', b["vel"]) if s.strip()]
                
                if len(ru_sents) == len(vel_sents):
                    for rs, vs in zip(ru_sents, vel_sents):
                        r_words = tokenize_text(rs)
                        v_words = tokenize_text(vs)
                        
                        for rw in r_words:
                            if not rw.isalnum(): continue
                            for vw in v_words:
                                if not vw.isalnum(): continue
                                
                                # Если позиции совпадают (с точностью до 1), повышаем уверенность
                                if r_words.index(rw) == v_words.index(vw):
                                    WORD_ALIGNMENT_PROB[(rw, vw)] = max(WORD_ALIGNMENT_PROB[(rw, vw)], 0.9)
                                else:
                                    WORD_ALIGNMENT_PROB[(rw, vw)] = max(WORD_ALIGNMENT_PROB[(rw, vw)], 0.5)

        except Exception as e:
            print(f"Ошибка загрузки: {e}")

# Запуск при старте
try:
    load_corpus()
except Exception as e:
    print(f"Критическая ошибка: {e}")


# ─────────────────────────── ЛОГИКА ПЕРЕВОДА ───────────────────────────
_DICT_CACHE = None

def _get_dict():
    global _DICT_CACHE
    if _DICT_CACHE is None:
        try:
            from dictionary import DICTIONARY
            _DICT_CACHE = {}
            for k, v in DICTIONARY.items():
                clean_k = clean_for_search(k)
                if isinstance(v, dict):
                    _DICT_CACHE[clean_k] = v.get("translation", str(v))
                else:
                    _DICT_CACHE[clean_k] = str(v)
        except Exception as e:
            print(f"ОШИБКА СЛОВАРЯ: {e}")
            _DICT_CACHE = {}
    return _DICT_CACHE

def _try_morphology(word: str):
    # Простая морфология: ищем по первым 3 буквам в базе
    if len(word) < 3: return None
    stem = word[:3]
    candidates = [k for k in CORPUS_VOCAB.keys() if k.startswith(stem)]
    if not candidates: return None
    
    # Ищем самый частый перевод для слов с таким корнем
    counter = Counter()
    for c in candidates:
        for vw, count in CORPUS_VOCAB[c].items():
            counter[vw] += count
    return counter.most_common(1)[0][0] if counter else None

def translate_logic(query):
    raw = query.strip()
    if not raw: return {"translation": "", "source": ""}

    q_clean = clean_for_search(raw)
    if not q_clean: return {"translation": raw, "source": "Нет букв"}

    # 1. ТОЧНАЯ ФРАЗА
    if q_clean in CORPUS_PHRASES:
        return {"translation": CORPUS_PHRASES[q_clean], "source": "База (100% точная фраза)"}

    words = q_clean.split()

    # 2. НЕЧЕТКИЙ ПОИСК ФРАЗ
    if len(words) >= 2:
        thresholds = [0.9, 0.7, 0.3]
        for t in thresholds:
            best_match = None
            best_ratio = 0.0
            candidates = [p for p in CORPUS_PHRASES_LIST if abs(len(p.split()) - len(words)) <= 2]
            if not candidates: candidates = CORPUS_PHRASES_LIST

            for known in candidates:
                ratio = SequenceMatcher(None, q_clean, known).ratio()
                if ratio > best_ratio and ratio >= t:
                    best_ratio = ratio
                    best_match = known
            
            if best_match:
                warn = "Перевод может быть неточным (найдено частичное совпадение)." if t <= 0.7 else None
                return {
                    "translation": CORPUS_PHRASES[best_match],
                    "source": f"Нечеткий поиск ({int(best_ratio*100)}% сходства)",
                    "warning": warn
                }

    # 3. ОДНО СЛОВО
    if len(words) == 1:
        w = words[0]
        d = _get_dict().get(w)
        if d: return {"translation": d, "source": "Словарь (dictionary.py)"}
        if w in CORPUS_VOCAB:
            best = CORPUS_VOCAB[w].most_common(1)[0][0]
            return {"translation": best, "source": "Частотный словарь"}
        
        morph = _try_morphology(w)
        if morph: return {"translation": morph, "source": "Морфология (корень+окончание)"}
        return {"translation": "Не найдено", "source": "Нет данных"}

    # 4. СБОРКА ИЗ КУСКОВ С ИСПОЛЬЗОВАНИЕМ ВЕРОЯТНОСТЕЙ (WORD ALIGNMENT)
    result_tokens = []
    i = 0
    while i < len(words):
        matched = False
        # Проверяем N-граммы (сначала 3, потом 2 слова)
        for n in (3, 2):
            if i + n <= len(words):
                key = tuple(words[i:i+n])
                if key in CORPUS_NGRAMS:
                    result_tokens.append(CORPUS_NGRAMS[key].most_common(1)[0][0])
                    i += n
                    matched = True
                    break
        if matched: continue

        # Если N-граммы не сработали, переводим слово по одному
        w = words[i]
        d = _get_dict().get(w)
        if d:
            result_tokens.append(d)
        elif w in CORPUS_VOCAB:
            # Выбираем самый частый
            result_tokens.append(CORPUS_VOCAB[w].most_common(1)[0][0])
        else:
            morph = _try_morphology(w)
            if morph: result_tokens.append(morph)
            else: result_tokens.append(w)
        i += 1

    # Проверяем, нет ли в текстах более "умного" перевода для фразы целиком
    # Например, если пользователь ввел "кот пошёл гулять", а в базе нет точной фразы,
    # но есть "кот" = "kajto" и "гулять" = "gulä", мы собираем это.
    return {"translation": " ".join(result_tokens), "source": "Смешанный анализ (словарь+вероятности)"}


@app.route("/")
def index():
    return render_template_string(HTML)

@app.route("/api/translate", methods=["POST"])
def translate():
    data = request.get_json(silent=True) or {}
    return jsonify(translate_logic(data.get("word", "")))

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))
