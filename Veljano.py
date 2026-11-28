from flask import Flask, render_template_string, request, jsonify
from collections import Counter, defaultdict
from difflib import SequenceMatcher
import urllib.request
import math
import re
import os
import threading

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
<title>Нейро-переводчик Veljano AI (PRO MAX)</title>
<style>
  * { box-sizing: border-box; }
  body { font-family: -apple-system, BlinkMacSystemFont, sans-serif; background: linear-gradient(135deg, #0f172a, #334155); min-height: 100vh; display: flex; justify-content: center; padding: 20px; margin: 0; color: #fff;}
  .wrap { width: 100%; max-width: 650px; }
  .card { background: #1e293b; padding: 30px; border-radius: 20px; box-shadow: 0 25px 50px -12px rgba(0,0,0,0.5); border: 1px solid #334155; }
  h2 { margin-top: 0; font-weight: 800; letter-spacing: -0.5px; background: -webkit-linear-gradient(45deg, #38bdf8, #818cf8); -webkit-background-clip: text; -webkit-text-fill-color: transparent; }
  input { width: 100%; padding: 16px; margin-bottom: 20px; background: #0f172a; border: 2px solid #334155; border-radius: 12px; font-size: 16px; color: #fff; outline: none; transition: border-color 0.3s; }
  input:focus { border-color: #38bdf8; }
  button { width: 100%; padding: 16px; background: linear-gradient(135deg, #38bdf8, #818cf8); color: #fff; border: none; border-radius: 12px; cursor: pointer; font-size: 16px; font-weight: bold; transition: transform 0.2s; }
  button:active { transform: scale(0.98); }
  .result { margin-top: 20px; padding: 20px; background: #0f172a; border-radius: 12px; display: none; border: 1px solid #334155; line-height: 1.6; }
  .result.show { display: block; }
  .word { font-size: 26px; font-weight: 800; color: #38bdf8; white-space: pre-wrap; margin-bottom: 10px;}
  .warning { color: #fbbf24; font-size: 14px; font-weight: 600; margin-top: 10px; padding: 12px; background: rgba(251, 191, 36, 0.1); border-left: 4px solid #fbbf24; border-radius: 4px;}
  .source { font-size: 13px; color: #94a3b8; margin-top: 10px; font-family: monospace; }
</style>
</head>
<body>
<div class="wrap">
  <div class="card">
    <h2>Veljano AI: PRO MAX</h2>
    <input type="text" id="word" placeholder="Введите текст..." onkeypress="if(event.key==='Enter') doTranslate()">
    <button onclick="doTranslate()">Анализировать и перевести</button>
    <div class="result" id="result"></div>
  </div>
</div>
<script>
  async function doTranslate() {
    const w = document.getElementById('word').value;
    if(!w.trim()) return;
    const res = document.getElementById('result');
    res.className = 'result show';
    res.innerHTML = '<span style="color:#38bdf8;">⚡ Глубокий анализ контекста...</span>';
    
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
      html += `<div class="source">[ ${d.source} ]</div>`;
      
      res.innerHTML = html;
    } catch (err) {
      res.innerHTML = `<div style="color:#f87171; font-weight:bold;">Критический сбой: ${err.message}</div>`;
    }
  }
</script>
</body>
</html>
"""

# ─────────────────────────── ГЛОБАЛЬНЫЕ СТРУКТУРЫ ───────────────────────────
CORPUS_BLOCKS = []
CORPUS_VOCAB = defaultdict(Counter)
CORPUS_PHRASES = {}                    
CORPUS_PHRASES_LIST = []               
CORPUS_NGRAMS = defaultdict(Counter)   

STRICT_DICTIONARY = {} 
WORD_ALIGNMENT_PROB = defaultdict(float) 
IDF_CACHE = {} 
IS_LOADED = False

# ─────────────────────────── NLP УТИЛИТЫ ───────────────────────────
def clean_text(text):
    """Убирает пунктуацию, приводит к нижнему регистру"""
    return re.sub(r"[^\w\s]", "", text.lower()).strip()

def tokenize(text):
    """Разбивает на слова, отбрасывая пунктуацию (для анализа)"""
    return re.findall(r"[\w'’]+", text.lower())

def get_longest_common_substring(s1, s2):
    """Находит самый длинный общий корень (LCS) для морфологии"""
    m = [[0] * (len(s2) + 1) for _ in range(len(s1) + 1)]
    longest, x_longest = 0, 0
    for x in range(1, len(s1) + 1):
        for y in range(1, len(s2) + 1):
            if s1[x - 1] == s2[y - 1]:
                m[x][y] = m[x - 1][y - 1] + 1
                if m[x][y] > longest:
                    longest = m[x][y]
                    x_longest = x
            else:
                m[x][y] = 0
    return s1[x_longest - longest: x_longest]

def compute_idf(documents):
    """Считает IDF (Inverse Document Frequency) для фраз"""
    N = len(documents)
    df = defaultdict(int)
    for doc in documents:
        words = set(doc.split())
        for w in words:
            df[w] += 1
    return {w: math.log(N / (1 + count)) for w, count in df.items()}

# ─────────────────────────── ВЫРАВНИВАНИЕ ───────────────────────────
def needleman_wunsch_align(tokens1, tokens2):
    n, m = len(tokens1), len(tokens2)
    score = [[0] * (m + 1) for _ in range(n + 1)]
    match, mismatch, gap = 2, -1, -1
    
    for i in range(n + 1): score[i][0] = gap * i
    for j in range(m + 1): score[0][j] = gap * j
        
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            s = match if (tokens1[i-1].isalnum() and tokens2[j-1].isalnum()) else mismatch
            score[i][j] = max(score[i-1][j-1] + s, score[i-1][j] + gap, score[i][j-1] + gap)
            
    alignments = []
    i, j = n, m
    while i > 0 or j > 0:
        if i > 0 and j > 0:
            s = match if (tokens1[i-1].isalnum() and tokens2[j-1].isalnum()) else mismatch
            if score[i][j] == score[i-1][j-1] + s:
                alignments.append((tokens1[i-1], tokens2[j-1]))
                i -= 1; j -= 1; continue
        if i > 0 and score[i][j] == score[i-1][j] + gap:
            alignments.append((tokens1[i-1], "")); i -= 1
        else:
            alignments.append(("", tokens2[j-1])); j -= 1
    return alignments[::-1]

# ─────────────────────────── ЗАГРУЗКА И ОБУЧЕНИЕ ───────────────────────────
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
    global CORPUS_BLOCKS, CORPUS_VOCAB, CORPUS_PHRASES, CORPUS_PHRASES_LIST, CORPUS_NGRAMS, WORD_ALIGNMENT_PROB, STRICT_DICTIONARY, IDF_CACHE, IS_LOADED
    
    for url in CORPUS_URLS:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            text = urllib.request.urlopen(req, timeout=15).read().decode("utf-8", "replace")
            blocks = parse_corpus_text(text)
            
            for b in blocks:
                CORPUS_BLOCKS.append(b)
                ru_clean = clean_text(b["ru"])
                vel_clean = b["vel"].strip()
                
                ru_words = ru_clean.split()
                vel_words = tokenize(vel_clean)
                
                # 1. СТРОГИЙ СЛОВАРЬ (Одиночные слова)
                if len(ru_words) == 1 and len(vel_words) == 1:
                    STRICT_DICTIONARY[ru_words[0]] = vel_clean
                    continue

                # 2. УМНОЕ ВЫРАВНИВАНИЕ ПРЕДЛОЖЕНИЙ
                ru_sents = [s.strip() for s in re.split(r'(?<=[.!?])\s+', b["ru"]) if s.strip()]
                vel_sents = [s.strip() for s in re.split(r'(?<=[.!?])\s+', b["vel"]) if s.strip()]
                
                # Если предложений поровну, выравниваем их 1 к 1
                if len(ru_sents) == len(vel_sents) and len(ru_sents) > 1:
                    for rs, vs in zip(ru_sents, vel_sents):
                        c_rs = clean_text(rs)
                        if c_rs:
                            CORPUS_PHRASES[c_rs] = vs.strip()
                            CORPUS_PHRASES_LIST.append(c_rs)
                else:
                    if ru_clean:
                        CORPUS_PHRASES[ru_clean] = vel_clean
                        CORPUS_PHRASES_LIST.append(ru_clean)

                # 3. ВЫРАВНИВАНИЕ СЛОВ (N-граммы и контекст)
                ru_tokens = tokenize(b["ru"])
                vel_tokens = tokenize(b["vel"])
                if not ru_tokens or not vel_tokens: continue

                aligned_pairs = needleman_wunsch_align(ru_tokens, vel_tokens)
                valid_pairs = []
                
                for rw, vw in aligned_pairs:
                    if rw and vw and rw.isalnum() and vw.isalnum():
                        valid_pairs.append((rw, vw))
                        CORPUS_VOCAB[rw][vw] += 1

                for k in range(len(valid_pairs)):
                    for n in (2, 3):
                        if k + n <= len(valid_pairs):
                            ru_ng = tuple(p[0] for p in valid_pairs[k:k+n])
                            vel_ng = " ".join(p[1] for p in valid_pairs[k:k+n])
                            CORPUS_NGRAMS[ru_ng][vel_ng] += 1

            # 4. ВЕРОЯТНОСТНАЯ МАТРИЦА (Word Alignment Probabilities)
            for b in blocks:
                ru_sents = [s.strip() for s in re.split(r'(?<=[.!?])\s+', b["ru"]) if s.strip()]
                vel_sents = [s.strip() for s in re.split(r'(?<=[.!?])\s+', b["vel"]) if s.strip()]
                if len(ru_sents) == len(vel_sents):
                    for rs, vs in zip(ru_sents, vel_sents):
                        r_words = tokenize(rs)
                        v_words = tokenize(vs)
                        for rw in r_words:
                            if not rw.isalnum(): continue
                            for vw in v_words:
                                if not vw.isalnum(): continue
                                if r_words.index(rw) == v_words.index(vw):
                                    WORD_ALIGNMENT_PROB[(rw, vw)] = max(WORD_ALIGNMENT_PROB[(rw, vw)], 0.9)
                                else:
                                    WORD_ALIGNMENT_PROB[(rw, vw)] = max(WORD_ALIGNMENT_PROB[(rw, vw)], 0.5)

            # 5. ВЫЧИСЛЕНИЕ TF-IDF ДЛЯ УМНОГО ПОИСКА
            IDF_CACHE = compute_idf(CORPUS_PHRASES_LIST)
            IS_LOADED = True
            print("База знаний Veljano успешно загружена и обучена.")
            
        except Exception as e:
            print(f"Ошибка загрузки: {e}")

# Запускаем загрузку в фоновом потоке (чтобы сервер не падал)
threading.Thread(target=load_corpus, daemon=True).start()

# ─────────────────────────── МОРФОЛОГИЯ ───────────────────────────
def _try_morphology(word):
    if len(word) < 3: return None
    candidates = []
    
    # Ищем слова в словаре, с которыми у нас есть общий длинный корень
    for known_word in CORPUS_VOCAB.keys():
        lcs = get_longest_common_substring(word, known_word)
        # Если корень больше 3 букв - это однокоренное слово
        if len(lcs) >= 3:
            candidates.append((known_word, len(lcs)))
            
    if not candidates:
        return None
        
    # Берем слово с самым длинным общим корнем
    candidates.sort(key=lambda x: x[1], reverse=True)
    best_known = candidates[0][0]
    
    # Берем самый частый перевод этого слова
    v_translations = CORPUS_VOCAB[best_known]
    if not v_translations: return None
    best_v_word = v_translations.most_common(1)[0][0]
    
    # Пытаемся приклеить окончание
    # (Упрощенно: заменяем русский корень на вэльянский корень)
    r_root = get_longest_common_substring(word, best_known)
    v_root = get_longest_common_substring(best_v_word, best_v_word) # Заглушка
    r_suffix = word[len(r_root):]
    
    # Если мы просто нашли слово в другом падеже, возвращаем найденный перевод
    return best_v_word

# ─────────────────────────── ЛОГИКА ПЕРЕВОДА ───────────────────────────
def _get_dict():
    try:
        from dictionary import DICTIONARY
        d = {}
        for k, v in DICTIONARY.items():
            clean_k = clean_text(k)
            d[clean_k] = v.get("translation", str(v)) if isinstance(v, dict) else str(v)
        return d
    except:
        return {}

# Умный поиск с TF-IDF
def _smart_fuzzy_search(q_clean):
    words = q_clean.split()
    best_match = None
    best_score = 0.0
    
    for known in CORPUS_PHRASES_LIST:
        # Проверяем длину, чтобы не сравнивать предложение со словом
        if abs(len(known.split()) - len(words)) > 2: continue
        
        matcher = SequenceMatcher(None, q_clean, known)
        ratio = matcher.ratio()
        
        # Умное взвешивание: если важные слова (с высоким IDF) совпали, повышаем балл
        matched_blocks = matcher.get_matching_blocks()
        idf_score = 0
        total_idf = 0
        
        for block in matched_blocks:
            match_text = q_clean[block.a:block.a+block.size]
            for w in match_text.split():
                idf_score += IDF_CACHE.get(w, 1.0)
        
        for w in q_clean.split():
            total_idf += IDF_CACHE.get(w, 1.0)
            
        final_score = ratio * 0.7 + (idf_score / max(total_idf, 1)) * 0.3
        
        if final_score > best_score:
            best_score = final_score
            best_match = known
            
    return best_match, best_score

def _translate_single_phrase(q_clean):
    words = q_clean.split()
    
    # 1. СТРОГИЙ СЛОВАРЬ
    if len(words) == 1 and words[0] in STRICT_DICTIONARY:
        return {"translation": STRICT_DICTIONARY[words[0]], "source": "Строгий словарь"}

    # 2. ТОЧНАЯ ФРАЗА
    if q_clean in CORPUS_PHRASES:
        return {"translation": CORPUS_PHRASES[q_clean], "source": "Точная фраза (100%)"}

    # 3. УМНЫЙ FUZZY ПОИСК (С TF-IDF)
    if len(words) >= 2:
        match, score = _smart_fuzzy_search(q_clean)
        if match and score >= 0.9:
            return {"translation": CORPUS_PHRASES[match], "source": f"Умный поиск ({int(score*100)}%)"}
        elif match and score >= 0.7:
            return {"translation": CORPUS_PHRASES[match], "source": f"Умный поиск ({int(score*100)}%)", "warning": "Найдено близкое совпадение."}
        elif match and score >= 0.4:
             return {"translation": CORPUS_PHRASES[match], "source": f"Умный поиск ({int(score*100)}%)", "warning": "Перевод может быть неточным."}

    # 4. СЛОВАРИ
    d = _get_dict()
    if len(words) == 1:
        if words[0] in d: return {"translation": d[words[0]], "source": "Словарь Python"}
        if words[0] in CORPUS_VOCAB:
            return {"translation": CORPUS_VOCAB[words[0]].most_common(1)[0][0], "source": "Частотный словарь"}
            
        morph = _try_morphology(words[0])
        if morph: return {"translation": morph, "source": "Морфологический анализ"}

    # 5. СБОРКА ИЗ N-ГРАММ
    result_tokens = []
    i = 0
    while i < len(words):
        matched = False
        for n in (3, 2):
            if i + n <= len(words):
                key = tuple(words[i:i+n])
                if key in CORPUS_NGRAMS:
                    result_tokens.append(CORPUS_NGRAMS[key].most_common(1)[0][0])
                    i += n
                    matched = True
                    break
        if matched: continue

        w = words[i]
        if w in STRICT_DICTIONARY: result_tokens.append(STRICT_DICTIONARY[w])
        elif w in d: result_tokens.append(d[w])
        elif w in CORPUS_VOCAB: result_tokens.append(CORPUS_VOCAB[w].most_common(1)[0][0])
        else:
            morph = _try_morphology(w)
            if morph: result_tokens.append(morph)
            else: result_tokens.append(w)
        i += 1

    return {"translation": " ".join(result_tokens), "source": "Сборка из кусков (N-граммы)"}


def translate_logic(query):
    raw = query.strip()
    if not raw: return {"translation": "", "source": ""}

    q_clean = clean_text(raw)
    if not q_clean: return {"translation": raw, "source": "Нет букв"}

    if q_clean in CORPUS_PHRASES:
        return {"translation": CORPUS_PHRASES[q_clean], "source": "Точная фраза (100%)"}

    sentences = [s.strip() for s in re.split(r'(?<=[.!?])\s+', raw) if s.strip()]
    if len(sentences) <= 1:
        return _translate_single_phrase(q_clean)

    translated_parts = []
    sources = set()
    has_warning = False

    for sent in sentences:
        sent_clean = clean_text(sent)
        if not sent_clean: continue
        
        if sent_clean in CORPUS_PHRASES:
            translated_parts.append(CORPUS_PHRASES[sent_clean])
            sources.add("Точная фраза")
            continue
            
        res = _translate_single_phrase(sent_clean)
        translated_parts.append(res["translation"])
        
        if "Строгий" in res["source"]: sources.add("Строгий словарь")
        elif "Умный поиск" in res["source"]:
            sources.add("Умный поиск")
            has_warning = True
        elif "Словарь" in res["source"]: sources.add("Словарь")
        else: sources.add("Сборка")

    result = {
        "translation": " ".join(translated_parts),
        "source": f"NLP Анализ ({' + '.join(sources)})"
    }
    if has_warning:
        result["warning"] = "Некоторые части перевода были найдены с помощью нечеткого анализа."
    return result


@app.route("/")
def index():
    return render_template_string(HTML)

@app.route("/api/translate", methods=["POST"])
def translate():
    if not IS_LOADED:
        return jsonify({"translation": "Подождите...", "source": "Сервер загружает базу знаний в фоне", "warning": "Пожалуйста, повторите запрос через 3-5 секунд."})
        
    data = request.get_json(silent=True) or {}
    return jsonify(translate_logic(data.get("word", "")))

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))
