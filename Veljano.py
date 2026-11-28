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
<title>Переводчик Veljano AI</title>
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
  .word { font-size: 24px; font-weight: bold; color: #764ba2; white-space: pre-wrap; margin-bottom: 5px;}
  .warning { color: #d97706; font-size: 13px; font-weight: bold; margin-top: 5px; }
  .source { font-size: 12px; color: #888; margin-top: 5px; font-style: italic; }
</style>
</head>
<body>
<div class="wrap">
  <div class="card">
    <h2 style="margin-top:0; color:#333;">Нейро-переводчик</h2>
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
CORPUS_BLOCKS = []
CORPUS_VOCAB = defaultdict(Counter)
CORPUS_PHRASES = {}          # {ru_clean: vel_clean}
CORPUS_PHRASES_LIST = []     # Список ключей для нечеткого поиска
CORPUS_NGRAMS = defaultdict(Counter)
CORPUS_CONTEXT = defaultdict(list)
CORPUS_RU_STEMS = defaultdict(Counter)
CORPUS_RU_ENDINGS = defaultdict(Counter)


def _norm_ru(text: str) -> str:
    return re.sub(r"[^\w\s]", "", text.lower()).strip()


def parse_corpus_text(text):
    blocks = []
    positions = [(m.group(1), m.start(), m.end())
                 for m in re.finditer(r"^\s*(\d+)\)\s*$", text, re.MULTILINE)]
    for idx, (_num, _start, body_start) in enumerate(positions):
        body_end = positions[idx + 1][1] if idx + 1 < len(positions) else len(text)
        body = text[body_start:body_end]
        block = {"ru": "", "vel": ""}
        for line in body.splitlines():
            m = re.match(r"^\s*(ru|vel|engl|eng|en)\s*:\s*(.*)$", line, re.IGNORECASE)
            if not m:
                continue
            key = m.group(1).lower()
            if key in ("engl", "eng", "en"):
                key = "eng"
            if key == "ru":
                block["ru"] = m.group(2).strip()
            if key == "vel":
                block["vel"] = m.group(2).strip()
        if block["ru"] and block["vel"]:
            blocks.append(block)
    return blocks


def _align_words(ru_words, vel_words):
    if len(ru_words) == len(vel_words):
        return list(zip(ru_words, vel_words))
    pairs = []
    if not ru_words or not vel_words:
        return pairs
    i = j = 0
    while i < len(ru_words) and j < len(vel_words):
        ru_prog = (i + 1) / len(ru_words)
        vel_prog = (j + 1) / len(vel_words)
        pairs.append((ru_words[i], vel_words[j]))
        if ru_prog < vel_prog:
            i += 1
        elif vel_prog < ru_prog:
            j += 1
        else:
            i += 1
            j += 1
    while i < len(ru_words):
        pairs.append((ru_words[i], ""))
        i += 1
    while j < len(vel_words):
        pairs.append(("", vel_words[j]))
        j += 1
    return pairs


def extract_stem(word: str, length: int = 3) -> str:
    return word[:length] if len(word) >= length else word


def load_corpus():
    global CORPUS_BLOCKS, CORPUS_VOCAB, CORPUS_PHRASES, CORPUS_PHRASES_LIST, CORPUS_NGRAMS, CORPUS_CONTEXT, CORPUS_RU_STEMS, CORPUS_RU_ENDINGS
    CORPUS_BLOCKS = []
    CORPUS_VOCAB = defaultdict(Counter)
    CORPUS_PHRASES = {}
    CORPUS_PHRASES_LIST = []
    CORPUS_NGRAMS = defaultdict(Counter)
    CORPUS_CONTEXT = defaultdict(list)
    CORPUS_RU_STEMS = defaultdict(Counter)
    CORPUS_RU_ENDINGS = defaultdict(Counter)
    loaded = 0

    for url in CORPUS_URLS:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            text = urllib.request.urlopen(req, timeout=15).read().decode("utf-8", "replace")
            blocks = parse_corpus_text(text)
            loaded += 1
            for b in blocks:
                CORPUS_BLOCKS.append(b)
                
                # УЛУЧШЕНИЕ: Разбиваем длинные абзацы на отдельные предложения по точкам/воскл/вопрос
                ru_sentences = [s.strip() for s in re.split(r'(?<=[.!?])\s+', b["ru"]) if s.strip()]
                vel_sentences = [s.strip() for s in re.split(r'(?<=[.!?])\s+', b["vel"]) if s.strip()]
                
                # Если разбилось на одинаковое количество предложений, учим их как отдельные фразы
                if len(ru_sentences) == len(vel_sentences) and len(ru_sentences) > 1:
                    for rs, vs in zip(ru_sentences, vel_sentences):
                        ru_clean_s = _norm_ru(rs)
                        if ru_clean_s:
                            CORPUS_PHRASES[ru_clean_s] = vs
                            CORPUS_PHRASES_LIST.append(ru_clean_s)
                else:
                    # Иначе учим весь блок целиком
                    ru_clean = _norm_ru(b["ru"])
                    if ru_clean:
                        CORPUS_PHRASES[ru_clean] = b["vel"].strip()
                        CORPUS_PHRASES_LIST.append(ru_clean)

                # Для словаря и контекста все равно используем целые блоки
                ru_clean_block = _norm_ru(b["ru"])
                vel_clean_block = re.sub(r"[^\w\s'’]", "", b["vel"].strip()) 
                
                if not ru_clean_block or not vel_clean_block:
                    continue

                ru_words = ru_clean_block.split()
                vel_words = vel_clean_block.split()
                pairs = _align_words(ru_words, vel_words)

                for rw, vw in pairs:
                    if rw and vw:
                        CORPUS_VOCAB[rw][vw] += 1
                        r_stem = extract_stem(rw, 3)
                        if len(rw) > 3 and len(vw) > 3:
                            v_stem = extract_stem(vw, 3)
                            r_end = rw[3:]
                            v_end = vw[3:]
                            CORPUS_RU_STEMS[r_stem][v_stem] += 1
                            CORPUS_RU_ENDINGS[(r_stem, v_stem)][v_end] += 1
                        elif len(rw) <= 3 and len(vw) <= 3:
                            CORPUS_RU_STEMS[rw][vw] += 1

                for k, (rw, vw) in enumerate(pairs):
                    if not rw or not vw:
                        continue
                    left = pairs[k - 1][0] if k > 0 else ""
                    right = pairs[k + 1][0] if k + 1 < len(pairs) else ""
                    CORPUS_CONTEXT[rw].append((left, right, vw))

                for n in (2, 3):
                    for k in range(0, len(ru_words) - n + 1):
                        ru_ng = tuple(ru_words[k:k + n])
                        vel_ng = []
                        ok = True
                        for rw in ru_ng:
                            found = None
                            for idx_ in range(k, len(pairs)):
                                if pairs[idx_][0] == rw and pairs[idx_][1]:
                                    found = pairs[idx_][1]
                                    break
                            if not found:
                                ok = False
                                break
                            vel_ng.append(found)
                        if ok:
                            CORPUS_NGRAMS[ru_ng][" ".join(vel_ng)] += 1
        except Exception as e:
            print("Ошибка загрузки текстов:", e)

    return loaded, len(CORPUS_BLOCKS)

# Загружаем при старте
try:
    load_corpus()
except Exception as e:
    print(f"Критическая ошибка при старте load_corpus: {e}")


# ─────────────────────────── ПЕРЕВОДЧИК ───────────────────────────
_DICT_CACHE = None

def _get_dict():
    global _DICT_CACHE
    if _DICT_CACHE is None:
        try:
            from dictionary import DICTIONARY
            _DICT_CACHE = {}
            for k, v in DICTIONARY.items():
                clean_k = re.sub(r"[^\w\s]", "", k.lower()).strip()
                if isinstance(v, dict):
                    _DICT_CACHE[clean_k] = v.get("translation", str(v))
                else:
                    _DICT_CACHE[clean_k] = str(v)
        except Exception as e:
            print(f"ОШИБКА ЗАГРУЗКИ DICTIONARY: {e}")
            _DICT_CACHE = {}
    return _DICT_CACHE


def _dict_lookup(word: str):
    d = _get_dict()
    if word.lower() in d:
        return d[word.lower()]
    return None

def _try_morphology(word: str):
    r_stem = extract_stem(word, 3)
    if not r_stem or r_stem not in CORPUS_RU_STEMS:
        return None
    best_v_stem = CORPUS_RU_STEMS[r_stem].most_common(1)[0][0]
    if len(word) > 3:
        endings_key = (r_stem, best_v_stem)
        if endings_key in CORPUS_RU_ENDINGS and CORPUS_RU_ENDINGS[endings_key]:
            best_v_end = CORPUS_RU_ENDINGS[endings_key].most_common(1)[0][0]
            return best_v_stem + best_v_end
    return best_v_stem


def translate_logic(query):
    raw = query.strip()
    if not raw:
        return {"translation": "", "source": ""}

    q_clean = _norm_ru(raw)
    if not q_clean:
        return {"translation": raw, "source": "Нет букв"}

    # ── 1. ПОИСК ТОЧНОЙ ФРАЗЫ ───────────────────────────────────
    if q_clean in CORPUS_PHRASES:
        return {"translation": CORPUS_PHRASES[q_clean], "source": "База текстов (точная фраза)"}

    # ── 2. НЕЧЕТКИЙ ПОИСК (FUZZY MATCHING) ─────────────────────────
    # Если фраза состоит из 3+ слов, ищем похожие
    words = q_clean.split()
    if len(words) >= 3:
        thresholds = [0.9, 0.7, 0.3]
        for threshold in thresholds:
            best_match = None
            best_score = 0.0
            
            for known_phrase in CORPUS_PHRASES_LIST:
                # Сравниваем строки
                score = SequenceMatcher(None, q_clean, known_phrase).ratio()
                if score > best_score and score >= threshold:
                    best_score = score
                    best_match = known_phrase
            
            if best_match:
                warning = None
                if threshold <= 0.7:
                    warning = "Перевод может быть неточным (найдено частичное совпадение)."
                
                return {
                    "translation": CORPUS_PHRASES[best_match],
                    "source": f"Нечеткий поиск (совпадение {int(best_score*100)}%)",
                    "warning": warning
                }

    # ── 3. ОДНО СЛОВО ───────────────────────────────────────────
    if len(words) == 1:
        w = words[0]
        d = _dict_lookup(w)
        if d:
            return {"translation": d, "source": "Словарь (dictionary.py)"}
            
        if w in CORPUS_VOCAB and CORPUS_VOCAB[w]:
            best, cnt = CORPUS_VOCAB[w].most_common(1)[0]
            return {"translation": best, "source": f"Тексты (частотность: {cnt})"}
            
        morph = _try_morphology(w)
        if morph:
            return {"translation": morph, "source": "Морфология (корень + окончание)"}
            
        return {"translation": "Не найдено", "source": "Нет данных"}

    # ── 4. РАЗБИВКА ФРАЗЫ НА СЛОВА ──────────────────────────────
    result_tokens = []
    i = 0
    n_words = len(words)
    used_ngram = False
    used_morph = False

    while i < n_words:
        matched = False
        for n in (3, 2):
            if i + n > n_words:
                continue
            key = tuple(words[i:i + n])
            if key in CORPUS_NGRAMS and CORPUS_NGRAMS[key]:
                best_ng = CORPUS_NGRAMS[key].most_common(1)[0][0]
                result_tokens.append(best_ng)
                i += n
                matched = True
                used_ngram = True
                break

        if matched:
            continue

        w = words[i]
        d = _dict_lookup(w)
        if d:
            result_tokens.append(d)
        elif w in CORPUS_VOCAB and CORPUS_VOCAB[w]:
            result_tokens.append(CORPUS_VOCAB[w].most_common(1)[0][0])
        else:
            morph = _try_morphology(w)
            if morph:
                result_tokens.append(morph)
                used_morph = True
            else:
                left = words[i - 1] if i > 0 else ""
                right = words[i + 1] if i + 1 < n_words else ""
                form = None
                if w in CORPUS_CONTEXT:
                    for l, r, vw in CORPUS_CONTEXT[w]:
                        if l == left and r == right:
                            form = vw
                            break
                    if form is None:
                        for l, r, vw in CORPUS_CONTEXT[w]:
                            if l == left or r == right:
                                form = vw
                                break
                if form is None and w in CORPUS_VOCAB and CORPUS_VOCAB[w]:
                    form = CORPUS_VOCAB[w].most_common(1)[0][0]
                    
                if form:
                    result_tokens.append(form)
                else:
                    result_tokens.append(w)
        i += 1

    if used_ngram:
        source = "Смешанный анализ (n-граммы + словарь)"
    elif used_morph:
        source = "Смешанный анализ (морфология + словарь)"
    else:
        source = "Смешанный анализ (словарь + частотность)"
        
    return {"translation": " ".join(result_tokens), "source": source}


@app.route("/")
def index():
    return render_template_string(HTML)


@app.route("/api/translate", methods=["POST"])
def translate():
    data = request.get_json(silent=True) or {}
    return jsonify(translate_logic(data.get("word", "")))


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))
