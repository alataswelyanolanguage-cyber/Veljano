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
<title>Нейро-переводчик Veljano AI (v7.0 Ultimate)</title>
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
    <h2 style="margin-top:0; color:#333;">Переводчик v7.0</h2>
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
    res.innerHTML = 'Глубокий анализ...';
    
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
LINE_BLOCKS = []                        # Храним блоки построчно для пункта Б-Y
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
        ru_lines, vel_lines = [], []
        current_lang = None
        
        for line in block_text.splitlines():
            line = line.strip()
            if not line: continue
            m = re.match(r"^(ru|vel)\s*:\s*(.*)$", line, re.IGNORECASE)
            if m:
                current_lang = m.group(1).lower()
                content = m.group(2).strip()
                if current_lang == "ru": ru_lines.append(content)
                elif current_lang == "vel": vel_lines.append(content)
            else:
                if current_lang == "ru" and ru_lines: ru_lines[-1] += " " + line
                elif current_lang == "vel" and vel_lines: vel_lines[-1] += " " + line
                    
        if ru_lines and vel_lines:
            blocks.append({"ru": ru_lines, "vel": vel_lines})
    return blocks

# ─────────────────────────── ПУНКТ Б.4: УМНОЕ ВЫРАВНИВАНИЕ ───────────────────────────
def smart_align_by_frequency(r_words, v_words, target_word):
    """
    Пункт Б.4 (Y): Ищет нужное слово в текстах, используя частотный анализ.
    """
    r_counts = Counter(r_words)
    v_counts = Counter(v_words)
    
    # Ищем слово, которое встречается в вэльянском чаще, чем в русском
    for vw, v_count in v_counts.items():
        if v_count >= 2:
            for rw, r_count in r_counts.items():
                if r_count == 1:
                    v_indices = [i for i, w in enumerate(v_words) if w == vw]
                    r_indices = [i for i, w in enumerate(r_words) if w == rw]
                    
                    if not r_indices: continue
                    r_idx = r_indices[0]
                    
                    # Если первое вхождение совпадает по номеру
                    if v_indices[0] == r_idx:
                        aligned_r = list(r_words)
                        shift = 0
                        for v_idx in v_indices[1:]:
                            insert_pos = v_idx + shift
                            if insert_pos <= len(aligned_r):
                                aligned_r.insert(insert_pos, rw)
                                shift += 1
                                
                        if len(aligned_r) == len(v_words):
                            # Нашли выровненный вариант! Теперь ищем target_word
                            for i, (a_rw, a_vw) in enumerate(zip(aligned_r, v_words)):
                                if a_rw == target_word or a_vw == target_word:
                                    return a_vw if a_rw == target_word else a_rw
    return None

# ─────────────────────────── ОБУЧЕНИЕ ───────────────────────────
def train_engine():
    print("[NLP] Запуск предварительного обучения...")
    global LINE_BLOCKS
    for url in CORPUS_URLS:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            text = urllib.request.urlopen(req, timeout=15).read().decode("utf-8", "replace")
            blocks = parse_corpus_lines(text)
            LINE_BLOCKS = blocks
            
            for block in blocks:
                for r_line, v_line in zip(block["ru"], block["vel"]):
                    c_r = clean_text(r_line)
                    if not c_r: continue
                    
                    PHRASE_DICT[c_r] = v_line
                    r_words = tokenize(r_line)
                    v_words = tokenize(v_line)
                    
                    # Пункт 5: Если 1 слово = 1 слово
                    if len(r_words) == 1 and len(v_words) == 1:
                        STRICT_DICT[r_words[0]] = v_line
                        
                    # Генерация N-грамм для Пункта Б
                    for n in (2, 3, 4, 5, 6):
                        for i in range(len(r_words) - n + 1):
                            r_chunk = " ".join(r_words[i:i+n])
                            if i+n <= len(v_words):
                                v_chunk = " ".join(v_words[i:i+n])
                                GENERATED_NGRAMS[r_chunk][v_chunk] += 1
                                
            print("[NLP] Обучение завершено.")
            return True
        except Exception as e:
            print(f"[NLP] ОШИБКА: {e}")
    return False

IS_LOADED = train_engine()

# ─────────────────────────── ПУНКТ В: СЛЕПОЙ ПЕРЕВОД ───────────────────────────
def blind_translate(words, start_idx=0):
    """
    Пункт В: Если слова не найдены в словаре, переводим вслепую по позициям
    """
    results = []
    for w in words:
        # Пытаемся найти хоть что-то в словарях
        if w in STRICT_DICT:
            results.append(STRICT_DICT[w])
        elif w in CONTEXT_MEMORY:
            results.append(CONTEXT_MEMORY[w].most_common(1)[0][0])
        else:
            results.append(w) # Оставляем как есть
    return " ".join(results)

# ─────────────────────────── ПУНКТ Б: РАЗБИЕНИЕ ───────────────────────────
def split_and_translate(words):
    """
    Пункт Б: Разбивает фразу на 2, 3, 4... части.
    """
    n = len(words)
    if n == 0: return ""
    
    # Пункт Б.1: Ищем самый длинный кусок
    for length in range(min(6, n), 0, -1):
        chunk = " ".join(words[:length])
        if chunk in PHRASE_DICT:
            return PHRASE_DICT[chunk] + " " + split_and_translate(words[length:])
            
    # Пункт Б.2.1: Ищем N-граммы
    for length in range(min(6, n), 0, -1):
        chunk = " ".join(words[:length])
        if chunk in GENERATED_NGRAMS:
            best_v = GENERATED_NGRAMS[chunk].most_common(1)[0][0]
            return best_v + " " + split_and_translate(words[length:])
            
    # Пункт Б.2.3: Если ничего не нашли, переводим слово (или идем в Пункт Y)
    first_word = words[0]
    if first_word in STRICT_DICT:
        return STRICT_DICT[first_word] + " " + split_and_translate(words[1:])
        
    # Пункт Б.4 (Y): Ищем в текстах
    if first_word not in STRICT_DICT and first_word not in PHRASE_DICT:
        for block in LINE_BLOCKS:
            for r_line, v_line in zip(block["ru"], block["vel"]):
                if first_word in r_line.lower():
                    r_w = tokenize(r_line)
                    v_w = tokenize(v_line)
                    
                    if len(r_w) == len(v_w):
                        idx = r_w.index(first_word)
                        return v_w[idx] + " " + split_and_translate(words[1:])
                    else:
                        # Пункт Б.4.10: Умное выравнивание
                        aligned_res = smart_align_by_frequency(r_w, v_w, first_word)
                        if aligned_res:
                            return aligned_res + " " + split_and_translate(words[1:])

    # Пункт Б.2.4: Если совсем ничего — переводим вслепую
    return blind_translate(words)

def translate_logic(query):
    raw = query.strip()
    if not raw: return {"translation": "", "source": ""}

    q_clean = clean_text(raw)
    if not q_clean: return {"translation": raw, "source": "Нет букв"}

    # ── ПУНКТ А: 100% СОВПАДЕНИЕ ──
    if q_clean in PHRASE_DICT:
        return {"translation": PHRASE_DICT[q_clean], "source": "А: 100% Точная фраза"}
    if q_clean in STRICT_DICT:
        return {"translation": STRICT_DICT[q_clean], "source": "А: Строгий словарь"}
        
    words = tokenize(raw)

    # ── ПУНКТ А.2: СЛОВАРЬ PYTHON ──
    if len(words) == 1:
        try:
            from dictionary import DICTIONARY
            d = {clean_text(k): v.get("translation", str(v)) if isinstance(v, dict) else str(v) for k, v in DICTIONARY.items()}
            if q_clean in d:
                return {"translation": d[q_clean], "source": "А: Словарь Python"}
        except: pass

    # ── ПУНКТ Б: ФРАЗА БОЛЬШЕ 2 СЛОВ ──
    if len(words) > 1:
        res = split_and_translate(words)
        return {
            "translation": res,
            "source": "Б: Разбиение и сборка"
        }

    # ── ПУНКТ Б.4 (Y) ДЛЯ 1 СЛОВА ──
    if len(words) == 1:
        w = words[0]
        # Ищем в текстах по частотности
        for block in LINE_BLOCKS:
            for r_line, v_line in zip(block["ru"], block["vel"]):
                if w in r_line.lower():
                    r_w = tokenize(r_line)
                    v_w = tokenize(v_line)
                    
                    if len(r_w) == len(v_w):
                        idx = r_w.index(w)
                        return {"translation": v_w[idx], "source": "Б.4: Позиция в строке"}
                    else:
                        aligned_res = smart_align_by_frequency(r_w, v_w, w)
                        if aligned_res:
                            return {"translation": aligned_res, "source": "Б.4: Частотное выравнивание"}

    # ── ПУНКТ В: ВСЛЕПУЮ ──
    final_res = blind_translate(words)
    if final_res != raw:
        return {"translation": final_res, "source": "В: Слепой перевод"}
        
    return {"translation": raw, "source": "Не найдено", "warning": "Перевод не найден"}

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
