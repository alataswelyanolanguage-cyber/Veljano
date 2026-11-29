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
<title>Нейро-переводчик Veljano AI (v8.4 Ultimate)</title>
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
    <h2 style="margin-top:0; color:#333;">Переводчик v8.4</h2>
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
LINE_BLOCKS = []                        
GENERATED_NGRAMS = defaultdict(Counter) 

def clean_text(text):
    text = text.lower().replace('ё', 'е')
    return re.sub(r"[^\w\s]", "", text).strip()

def tokenize(text):
    return re.findall(r"[\w'’]+", text.lower())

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
                    
                    if len(r_words) == 1 and len(v_words) == 1:
                        STRICT_DICT[r_words[0]] = v_line
                        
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

def get_python_dict():
    try:
        from dictionary import DICTIONARY
        return {clean_text(k): v.get("translation", str(v)) if isinstance(v, dict) else str(v) for k, v in DICTIONARY.items()}
    except: return {}

PY_DICT = get_python_dict()

# ─────────────────────────── ПУНКТ А ───────────────────────────
def step_a(query):
    q_clean = clean_text(query)
    if q_clean in PHRASE_DICT: return PHRASE_DICT[q_clean], "А: Точная фраза"
    if q_clean in STRICT_DICT: return STRICT_DICT[q_clean], "А: Строгий словарь"
    if q_clean in PY_DICT: return PY_DICT[q_clean], "А: Словарь Python"
    return None, None

# ─────────────────────────── ПУНКТ Б ───────────────────────────
def step_b(query):
    words = query.split()
    if len(words) < 2: return None, None
    
    for length in range(2, len(words) + 1):
        for i in range(len(words) - length + 1):
            chunk = " ".join(words[i:i+length])
            if chunk in PHRASE_DICT:
                left = " ".join(words[:i])
                right = " ".join(words[i+length:])
                
                res_left = step_b(left)[0] if left else ""
                res_right = step_b(right)[0] if right else ""
                
                if (left and res_left) or (right and res_right) or (not left and not right):
                    return f"{res_left} {PHRASE_DICT[chunk]} {res_right}".strip(), "Б: Разбиение"
    return None, None

# ─────────────────────────── ПУНКТ В ───────────────────────────
def step_v(target_word):
    results = []
    for block in LINE_BLOCKS:
        for r_line, v_line in zip(block["ru"], block["vel"]):
            r_words = tokenize(r_line)
            v_words = tokenize(v_line)
            if target_word in r_words and len(r_words) == len(v_words):
                idx = r_words.index(target_word)
                results.append(v_words[idx])
    if results:
        return Counter(results).most_common(1)[0][0], "В: Позиционный поиск"
    return None, None

# ─────────────────────────── ПУНКТ Г ───────────────────────────
def step_g(target_word):
    for block in LINE_BLOCKS:
        for r_line, v_line in zip(block["ru"], block["vel"]):
            r_words = tokenize(r_line)
            v_words = tokenize(v_line)
            
            if target_word in r_words:
                known_r, known_v = [], []
                for rw in r_words:
                    res, _ = step_a(rw)
                    if res: 
                        known_r.append(rw)
                        known_v.append(res)
                        
                rem_r = [w for w in r_words if w not in known_r]
                rem_v = [w for w in v_words if w not in known_v]
                
                if len(rem_r) == 1 and rem_r[0] == target_word:
                    if len(rem_v) >= 1:
                        return rem_v[0], "Г: Метод исключения"
    return None, None

# ─────────────────────────── ПУНКТ Д ───────────────────────────
def smart_align_by_frequency(r_words, v_words, target_word):
    r_counts = Counter(r_words)
    v_counts = Counter(v_words)
    
    for vw, v_count in v_counts.items():
        if v_count >= 2:
            for rw, r_count in r_counts.items():
                if r_count == 1:
                    v_indices = [i for i, w in enumerate(v_words) if w == vw]
                    r_indices = [i for i, w in enumerate(r_words) if w == rw]
                    if not r_indices: continue
                    
                    if v_indices[0] == r_indices[0]:
                        aligned_r = list(r_words)
                        shift = 0
                        for v_idx in v_indices[1:]:
                            insert_pos = v_idx + shift
                            if insert_pos <= len(aligned_r):
                                aligned_r.insert(insert_pos, rw)
                                shift += 1
                        if len(aligned_r) == len(v_words):
                            for i, (a_rw, a_vw) in enumerate(zip(aligned_r, v_words)):
                                if a_rw == target_word or a_vw == target_word:
                                    return a_vw if a_rw == target_word else a_rw
    return None

def step_d(target_word):
    for block in LINE_BLOCKS:
        for r_line, v_line in zip(block["ru"], block["vel"]):
            r_words = tokenize(r_line)
            v_words = tokenize(v_line)
            if target_word in r_words and len(r_words) != len(v_words):
                res = smart_align_by_frequency(r_words, v_words, target_word)
                if res:
                    return res, "Д: Частотное выравнивание"
    return None, None

# ─────────────────────────── ПУНКТ Е ───────────────────────────
def step_e(target_word):
    for block in LINE_BLOCKS:
        for r_line, v_line in zip(block["ru"], block["vel"]):
            r_words = tokenize(r_line)
            v_words = tokenize(v_line)
            
            if target_word in r_words:
                # Схлопываем известные слова (Пункт Е.1)
                # Идем по русским словам. Если знаем перевод, заменяем на 1 маркер.
                known_r, known_v = [], []
                for rw in r_words:
                    res, _ = step_a(rw)
                    if res: 
                        known_r.append(rw)
                        known_v.append(res)
                
                # Делаем выровненные списки, заменяя известные слова на 1 общий токен
                # Это грубое приближение, но оно решает проблему "bon tunô"
                aligned_r = [w for w in r_words]
                aligned_v = [w for w in v_words]
                
                # Если "здравствуй" (1 слово) = "bon tuno" (2 слова), мы должны 
                # удалить "tuno" из v_words, чтобы индексы совпали
                # (Просто выкидываем известные вэльянские слова, если их больше, чем русских)
                
                # Упрощенная логика для склейки: 
                # Если слово вэльянское встречается в тексте перевода, но его нет в русском - удаляем
                if len(v_words) > len(r_words):
                    # Попробуем удалить лишние известные слова
                    diff = len(v_words) - len(r_words)
                    removed = 0
                    new_v = []
                    for vw in v_words:
                        # Проверяем, есть ли слово в словаре
                        is_known = False
                        for rw, vw_trans in PY_DICT.items():
                            if vw_trans == vw:
                                is_known = True
                                break
                        if is_known and removed < diff:
                            removed += 1
                            continue
                        new_v.append(vw)
                    aligned_v = new_v
                
                # Теперь слепое выравнивание
                idx = r_words.index(target_word)
                if idx < len(aligned_v):
                    return aligned_v[idx], "Е: Слепое позиционное"
                    
    return None, None

# ─────────────────────────── ГЛАВНЫЙ ДВИЖОК ───────────────────────────
def translate_logic(query):
    raw = query.strip()
    if not raw: return {"translation": "", "source": ""}
    
    q_clean = clean_text(raw)
    if not q_clean: return {"translation": raw, "source": "Нет букв"}

    res, src = step_a(raw)
    if res: return {"translation": res, "source": src}

    words = q_clean.split()
    if len(words) > 1:
        res, src = step_b(q_clean)
        if res: return {"translation": res, "source": src}
        
    final_words = []
    sources_used = set()
    
    for w in words:
        res, src = step_a(w)
        if res: 
            final_words.append(res)
            sources_used.add(src)
            continue
            
        res, src = step_v(w)
        if res:
            final_words.append(res)
            sources_used.add(src)
            continue
            
        res, src = step_g(w)
        if res:
            final_words.append(res)
            sources_used.add(src)
            continue
            
        res, src = step_d(w)
        if res:
            final_words.append(res)
            sources_used.add(src)
            continue
            
        res, src = step_e(w)
        if res:
            final_words.append(res)
            sources_used.add(src)
        else:
            final_words.append(w)
            sources_used.add("Не найдено")

    warning = None
    if "Е: Слепое позиционное" in sources_used:
        warning = "Слово переведено вслепую."
    elif sources_used == {"Не найдено"}:
        warning = "Перевод не найден."

    return {
        "translation": " ".join(final_words),
        "source": " + ".join(sources_used),
        "warning": warning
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
