from flask import Flask, render_template_string, request, jsonify
from collections import Counter, defaultdict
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
<title>Нейро-переводчик Veljano AI (v6.3 Ultimate)</title>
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
    <h2 style="margin-top:0; color:#333;">Переводчик v6.3</h2>
    <input type="text" id="word" placeholder="Введите текст..." onkeypress="if(event.key==='Enter') doTranslate()">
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
        method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({word: w})
      });
      const d = await r.json();
      let html = `<div class="word">${d.translation}</div>`;
      if (d.warning) html += `<div class="warning">⚠️ ${d.warning}</div>`;
      html += `<div class="source">Источник: ${d.source}</div>`;
      res.innerHTML = html;
    } catch (err) {
      res.innerHTML = `<div style="color:red;">Сбой: ${err.message}</div>`;
    }
  }
</script>
</body>
</html>
"""

# ─────────────────────────── БАЗА ЗНАНИЙ ───────────────────────────
PHRASE_DICT = {}                        
STRICT_DICT = {}                        
WORD_ALIGNMENT = defaultdict(Counter)   
CONTEXT_MEMORY = defaultdict(Counter)   
GENERATED_NGRAMS = defaultdict(Counter) 

def clean_text(text):
    text = text.lower().replace('ё', 'е')
    return re.sub(r"[^\w\s]", "", text).strip()

def tokenize(text):
    return re.findall(r"[\w'’]+", text.lower())

# ─────────────────────────── ПАРСЕР СТРОК ───────────────────────────
def parse_corpus_lines(text):
    blocks = []
    parts = re.split(r"^\s*(\d+)\)\s*$", text, flags=re.MULTILINE)
    
    for i in range(1, len(parts), 2):
        block_text = parts[i+1]
        
        ru_lines = []
        vel_lines = []
        current_lang = None
        
        for line in block_text.splitlines():
            line = line.strip()
            if not line: continue
            
            m = re.match(r"^(ru|vel)\s*:\s*(.*)$", line, re.IGNORECASE)
            if m:
                current_lang = m.group(1).lower()
                content = m.group(2).strip()
                if current_lang == "ru":
                    ru_lines.append(content)
                elif current_lang == "vel":
                    vel_lines.append(content)
            else:
                if current_lang == "ru" and ru_lines:
                    ru_lines[-1] += " " + line
                elif current_lang == "vel" and vel_lines:
                    vel_lines[-1] += " " + line
                    
        if ru_lines and vel_lines:
            blocks.append({"ru": ru_lines, "vel": vel_lines})
    return blocks

# ─────────────────────────── УМНОЕ ВЫРАВНИВАНИЕ (ПО ИНДЕКСАМ) ───────────────────────────
def smart_align_lines(r_words, v_words):
    """
    Выравнивает слова в строках разной длины, используя позиции (индексы) повторяющихся слов.
    """
    r_counts = Counter(r_words)
    v_counts = Counter(v_words)
    
    # Ищем повторяющиеся слова в вэльянском тексте
    for vw, count in v_counts.items():
        if count > 1:
            # Ищем кандидата в русском тексте (который встречается 1 раз)
            for rw, r_count in r_counts.items():
                if r_count == 1:
                    v_indices = [i for i, w in enumerate(v_words) if w == vw]
                    r_indices = [i for i, w in enumerate(r_words) if w == rw]
                    
                    if not r_indices: continue
                    r_idx = r_indices[0]
                    
                    # Если позиции первых вхождений совпадают (например, 3 = 3)
                    if v_indices[0] == r_idx:
                        # Делаем копию русского списка, чтобы не ломать оригинал
                        aligned_r = list(r_words)
                        
                        # Вставляем дубликаты русского слова на места вторых, третьих вхождений
                        # (с учетом сдвига индексов при вставке)
                        shift = 0
                        for v_idx in v_indices[1:]:
                            insert_pos = v_idx + shift
                            if insert_pos <= len(aligned_r):
                                aligned_r.insert(insert_pos, rw)
                                shift += 1
                                
                        # Проверяем, совпали ли длины после вставки
                        if len(aligned_r) == len(v_words):
                            return aligned_r
                            
    return r_words # Возвращаем как было, если выровнять не удалось

# ─────────────────────────── ОБУЧЕНИЕ ───────────────────────────
def train_engine():
    print("[NLP] Запуск предварительного обучения...")
    for url in CORPUS_URLS:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            text = urllib.request.urlopen(req, timeout=15).read().decode("utf-8", "replace")
            blocks = parse_corpus_lines(text)
            
            for block in blocks:
                for r_line, v_line in zip(block["ru"], block["vel"]):
                    c_r = clean_text(r_line)
                    if not c_r: continue
                    
                    PHRASE_DICT[c_r] = v_line
                    
                    r_words = tokenize(r_line)
                    v_words = tokenize(v_line)
                    
                    # Если длины не совпадают, пробуем выровнять по индексам
                    if len(r_words) != len(v_words):
                        r_words = smart_align_lines(r_words, v_words)
                    
                    # Теперь делаем жесткую привязку
                    if len(r_words) == len(v_words):
                        for i, (rw, vw) in enumerate(zip(r_words, v_words)):
                            # Если слово одиночное (строка из 1 слова)
                            if len(r_words) == 1:
                                STRICT_DICT[rw] = v_line
                                
                            WORD_ALIGNMENT[rw][vw] += 1
                            
                            left = r_words[i-1] if i > 0 else ""
                            right = r_words[i+1] if i < len(r_words)-1 else ""
                            CONTEXT_MEMORY[f"{rw}|{left}|{right}"][vw] += 1
                            
                    # Генерация N-грамм
                    for n in (2, 3, 4):
                        for i in range(len(r_words) - n + 1):
                            r_chunk = " ".join(r_words[i:i+n])
                            if i+n <= len(v_words):
                                v_chunk = " ".join(v_words[i:i+n])
                                GENERATED_NGRAMS[r_chunk][v_chunk] += 1
                                
            print(f"[NLP] Обучение завершено. Фраз: {len(PHRASE_DICT)}, Слов: {len(WORD_ALIGNMENT)}")
            return True
        except Exception as e:
            print(f"[NLP] ОШИБКА: {e}")
    return False

IS_LOADED = train_engine()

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
    if word in STRICT_DICT: return STRICT_DICT[word]
    if word in _get_dict(): return _get_dict()[word]
    
    ctx_key = f"{word}|{left_word}|{right_word}"
    if ctx_key in CONTEXT_MEMORY: return CONTEXT_MEMORY[ctx_key].most_common(1)[0][0]
    if word in WORD_ALIGNMENT: return WORD_ALIGNMENT[word].most_common(1)[0][0]
    
    return word

# ─────────────────────────── РАЗБИЕНИЕ И СБОРКА ───────────────────────────
def split_and_find(words):
    n = len(words)
    result_parts = []
    i = 0
    
    # ПУНКТ 1: Если фраза из одного слова, не разбиваем!
    if n == 1:
        return translate_word_smart(words[0])
    
    while i < n:
        matched = False
        
        whole_phrase = " ".join(words[i:])
        if whole_phrase in PHRASE_DICT:
            result_parts.append(PHRASE_DICT[whole_phrase])
            break
            
        # ПУНКТ 3: Ищем куски, только если слов больше одного
        for length in range(min(4, n - i), 0, -1):
            chunk = " ".join(words[i:i+length])
            
            if chunk in GENERATED_NGRAMS:
                best_v = GENERATED_NGRAMS[chunk].most_common(1)[0][0]
                result_parts.append(best_v)
                i += length
                matched = True
                break
                
        if matched:
            continue
            
        left_w = words[i-1] if i > 0 else ""
        right_w = words[i+1] if i < n-1 else ""
        result_parts.append(translate_word_smart(words[i], left_w, right_w))
        i += 1
        
    return " ".join(result_parts)

def translate_logic(query):
    raw = query.strip()
    if not raw: return {"translation": "", "source": ""}

    q_clean = clean_text(raw)
    if not q_clean: return {"translation": raw, "source": "Нет букв"}

    # 1. 100% точное совпадение
    if q_clean in PHRASE_DICT:
        return {"translation": PHRASE_DICT[q_clean], "source": "100% Точная фраза"}

    words = tokenize(raw)
    final_translation = split_and_find(words)
    
    if len(words) == 1:
         return {
            "translation": final_translation,
            "source": "Перевод слова (Позиции/Словарь)",
            "warning": "Слово не найдено в базе напрямую." if final_translation == words[0] else None
        }
    
    return {
        "translation": final_translation,
        "source": "Сборка по частям (N-граммы)",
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
