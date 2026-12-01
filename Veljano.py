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
<title>Нейро-переводчик Veljano AI (v8.6 RU/EN)</title>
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
    <h2 style="margin-top:0; color:#333;">Переводчик v8.6 (RU/EN → Veljano)</h2>
    <input type="text" id="word" placeholder="Введите текст (рус / англ)..." onkeypress="if(event.key==='Enter') doTranslate()">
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
PHRASE_DICT = {}                          # RU -> VEL (фраза)
STRICT_DICT = {}                          # RU -> VEL (1:1)
EN_PHRASE_DICT = {}                       # EN -> VEL (фраза)
EN_STRICT_DICT = {}                       # EN -> VEL (1:1)
LINE_BLOCKS = []                          # [{ru:[], en:[], vel:[]}]
GENERATED_NGRAMS = defaultdict(Counter)   # RU n-граммы -> VEL
EN_NGRAMS = defaultdict(Counter)          # EN n-граммы -> VEL

def clean_text(text):
    text = text.lower().replace('ё', 'е')
    return re.sub(r"[^\w\s]", "", text).strip()

def tokenize(text):
    return re.findall(r"[\w'’]+", text.lower())

def strip_lang_label(text):
    """Убирает ярлыки языков из результата: 'Vel:', 'Engl:', 'En:', 'Ru:', 'Рус:'."""
    if not text:
        return text
    text = re.sub(
        r"^\s*(Veljano|Velj|Vel|Engl|Eng|English|En|Ru|Rus|Рус)\s*:\s*",
        "", text, flags=re.IGNORECASE
    )
    if re.search(r"\s+(?:Engl|Eng|English)\s*:", text, re.IGNORECASE):
        text = re.split(r"\s+(?:Engl|Eng|English)\s*:", text, flags=re.IGNORECASE)[0]
    return text.strip()

def clean_translation(text):
    return strip_lang_label(text) if text else text

def levenshtein_distance(s1, s2):
    if len(s1) < len(s2):
        return levenshtein_distance(s2, s1)
    if len(s2) == 0:
        return len(s1)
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

def parse_corpus_lines(text):
    blocks = []
    parts = re.split(r"^\s*(\d+)\)\s*$", text, flags=re.MULTILINE)
    for i in range(1, len(parts), 2):
        block_text = parts[i + 1]
        ru_lines, en_lines, vel_lines = [], [], []
        current_lang = None

        for line in block_text.splitlines():
            line = line.strip()
            if not line:
                continue
            m = re.match(
                r"^(ru|rus|vel|velj|veljano|engl|eng|en|english)\s*:\s*(.*)$",
                line, re.IGNORECASE
            )
            if m:
                label = m.group(1).lower()
                content = m.group(2).strip()
                if label in ("ru", "rus"):
                    current_lang = "ru"
                    ru_lines.append(content)
                elif label in ("vel", "velj", "veljano"):
                    current_lang = "vel"
                    vel_lines.append(content)
                else:  # engl / eng / en / english
                    current_lang = "en"
                    en_lines.append(content)
            else:
                if current_lang == "ru" and ru_lines:
                    ru_lines[-1] += " " + line
                elif current_lang == "vel" and vel_lines:
                    vel_lines[-1] += " " + line
                elif current_lang == "en" and en_lines:
                    en_lines[-1] += " " + line

        # Чистим возможные ярлыки внутри значений
        ru_lines = [strip_lang_label(x) for x in ru_lines if x.strip()]
        en_lines = [strip_lang_label(x) for x in en_lines if x.strip()]
        vel_lines = [strip_lang_label(x) for x in vel_lines if x.strip()]

        if vel_lines and (ru_lines or en_lines):
            blocks.append({"ru": ru_lines, "en": en_lines, "vel": vel_lines})
    return blocks

def train_engine():
    global LINE_BLOCKS
    for url in CORPUS_URLS:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            text = urllib.request.urlopen(req, timeout=15).read().decode("utf-8", "replace")
            blocks = parse_corpus_lines(text)
            LINE_BLOCKS = blocks

            for block in blocks:
                vel = block["vel"]

                # RU → VEL
                for r_line, v_line in zip(block["ru"], vel):
                    c_r = clean_text(r_line)
                    if not c_r:
                        continue
                    PHRASE_DICT[c_r] = v_line
                    r_words = tokenize(r_line)
                    v_words = tokenize(v_line)
                    if len(r_words) == 1 and len(v_words) == 1:
                        STRICT_DICT[r_words[0]] = v_line
                    for n in (2, 3, 4, 5, 6):
                        for i in range(len(r_words) - n + 1):
                            r_chunk = " ".join(r_words[i:i + n])
                            if i + n <= len(v_words):
                                v_chunk = " ".join(v_words[i:i + n])
                                GENERATED_NGRAMS[r_chunk][v_chunk] += 1

                # EN → VEL
                for e_line, v_line in zip(block["en"], vel):
                    c_e = clean_text(e_line)
                    if not c_e:
                        continue
                    EN_PHRASE_DICT[c_e] = v_line
                    e_words = tokenize(e_line)
                    v_words = tokenize(v_line)
                    if len(e_words) == 1 and len(v_words) == 1:
                        EN_STRICT_DICT[e_words[0]] = v_line
                    for n in (2, 3, 4, 5, 6):
                        for i in range(len(e_words) - n + 1):
                            e_chunk = " ".join(e_words[i:i + n])
                            if i + n <= len(v_words):
                                v_chunk = " ".join(v_words[i:i + n])
                                EN_NGRAMS[e_chunk][v_chunk] += 1
            return True
        except Exception as e:
            print(f"[NLP] ОШИБКА: {e}")
    return False

IS_LOADED = train_engine()

def get_python_dict():
    try:
        from dictionary import DICTIONARY
        return {
            clean_text(k): v.get("translation", str(v)) if isinstance(v, dict) else str(v)
            for k, v in DICTIONARY.items()
        }
    except Exception:
        return {}

PY_DICT = get_python_dict()

def detect_lang(text):
    if re.search(r"[а-яА-ЯёЁ]", text):
        return "ru"
    if re.search(r"[a-zA-Z]", text):
        return "en"
    return "ru"

# ─────────────────────────── ШАГИ ───────────────────────────
def step_a(query, lang="ru"):
    q_clean = clean_text(query)
    pd = PHRASE_DICT if lang == "ru" else EN_PHRASE_DICT
    sd = STRICT_DICT if lang == "ru" else EN_STRICT_DICT
    if q_clean in pd:
        return pd[q_clean], "А: Точная фраза"
    if q_clean in sd:
        return sd[q_clean], "А: Строгий словарь"
    if q_clean in PY_DICT:
        return PY_DICT[q_clean], "А: Словарь Python"
    return None, None

def step_b(query, lang="ru"):
    words = query.split()
    if len(words) < 2:
        return None, None
    pd = PHRASE_DICT if lang == "ru" else EN_PHRASE_DICT
    for length in range(2, len(words) + 1):
        for i in range(len(words) - length + 1):
            chunk = " ".join(words[i:i + length])
            if chunk in pd:
                left = " ".join(words[:i])
                right = " ".join(words[i + length:])
                res_left = step_b(left, lang)[0] if left else ""
                res_right = step_b(right, lang)[0] if right else ""
                if (left and res_left) or (right and res_right) or (not left and not right):
                    return f"{res_left} {pd[chunk]} {res_right}".strip(), "Б: Разбиение"
    return None, None

def step_v(target_word, lang="ru"):
    results = []
    for block in LINE_BLOCKS:
        src_lines = block["ru"] if lang == "ru" else block["en"]
        for s_line, v_line in zip(src_lines, block["vel"]):
            s_words = tokenize(s_line)
            v_words = tokenize(v_line)
            if target_word in s_words and len(s_words) == len(v_words):
                idx = s_words.index(target_word)
                results.append(v_words[idx])
    if results:
        return Counter(results).most_common(1)[0][0], "В: Позиционный поиск"
    return None, None

def step_g(target_word, lang="ru"):
    for block in LINE_BLOCKS:
        src_lines = block["ru"] if lang == "ru" else block["en"]
        for s_line, v_line in zip(src_lines, block["vel"]):
            s_words = tokenize(s_line)
            v_words = tokenize(v_line)
            if target_word in s_words:
                known_s, known_v = [], []
                for sw in s_words:
                    res, _ = step_a(sw, lang)
                    if res:
                        known_s.append(sw)
                        known_v.append(res)
                rem_s = [w for w in s_words if w not in known_s]
                rem_v = [w for w in v_words if w not in known_v]
                if len(rem_s) == 1 and rem_s[0] == target_word and len(rem_v) >= 1:
                    return rem_v[0], "Г: Метод исключения"
    return None, None

def smart_align_by_frequency(s_words, v_words, target_word):
    s_counts = Counter(s_words)
    v_counts = Counter(v_words)
    for vw, v_count in v_counts.items():
        if v_count >= 2:
            for sw, s_count in s_counts.items():
                if s_count == 1:
                    v_indices = [i for i, w in enumerate(v_words) if w == vw]
                    s_indices = [i for i, w in enumerate(s_words) if w == sw]
                    if not s_indices:
                        continue
                    if v_indices[0] == s_indices[0]:
                        aligned_s = list(s_words)
                        shift = 0
                        for v_idx in v_indices[1:]:
                            insert_pos = v_idx + shift
                            if insert_pos <= len(aligned_s):
                                aligned_s.insert(insert_pos, sw)
                                shift += 1
                        if len(aligned_s) == len(v_words):
                            for i, (a_sw, a_vw) in enumerate(zip(aligned_s, v_words)):
                                if a_sw == target_word or a_vw == target_word:
                                    return a_vw if a_sw == target_word else a_sw
    return None

def step_d(target_word, lang="ru"):
    for block in LINE_BLOCKS:
        src_lines = block["ru"] if lang == "ru" else block["en"]
        for s_line, v_line in zip(src_lines, block["vel"]):
            s_words = tokenize(s_line)
            v_words = tokenize(v_line)
            if target_word in s_words and len(s_words) != len(v_words):
                res = smart_align_by_frequency(s_words, v_words, target_word)
                if res:
                    return res, "Д: Частотное выравнивание"
    return None, None

def step_ngram(target_word, lang="ru"):
    """Ж: подбор по n-граммам (ранее не использовались)."""
    ng = GENERATED_NGRAMS if lang == "ru" else EN_NGRAMS
    candidates = Counter()
    for ngram, trans_counts in ng.items():
        words = ngram.split()
        if target_word in words:
            pos = words.index(target_word)
            for v, cnt in trans_counts.items():
                v_words = v.split()
                if pos < len(v_words):
                    candidates[v_words[pos]] += cnt
    if candidates:
        return candidates.most_common(1)[0][0], "Ж: N-граммы"
    return None, None

def step_stem(target_word, lang="ru"):
    """З: корневой/префиксный поиск (для падежных и словообразовательных форм)."""
    if len(target_word) < 4:
        return None, None
    sd = STRICT_DICT if lang == "ru" else EN_STRICT_DICT
    best = None
    best_dist = 2
    for key, val in sd.items():
        if abs(len(key) - len(target_word)) > 2:
            continue
        d = levenshtein_distance(target_word, key)
        if d < best_dist:
            best_dist = d
            best = val
    if best:
        return best, "З: Корневой поиск"
    return None, None

def step_e(target_word, lang="ru"):
    best_match = None
    min_dist = 3
    for block in LINE_BLOCKS:
        src_lines = block["ru"] if lang == "ru" else block["en"]
        for s_line, v_line in zip(src_lines, block["vel"]):
            s_words = tokenize(s_line)
            v_words = tokenize(v_line)
            if target_word in s_words:
                for vw in v_words:
                    if len(target_word) > 3 and len(vw) > 3:
                        dist = levenshtein_distance(target_word, vw)
                        if dist < min_dist:
                            min_dist = dist
                            best_match = vw
    if best_match:
        return best_match, "Е: Поиск по похожести (Левенштейн)"
    return None, None

STEPS = [step_a, step_v, step_g, step_d, step_ngram, step_stem, step_e]

def _translate_one_word(word, primary_lang):
    other_lang = "en" if primary_lang == "ru" else "ru"
    for try_lang in (primary_lang, other_lang):
        for step in STEPS:
            try:
                res, src = step(word, try_lang)
            except Exception:
                res, src = None, None
            if res:
                return clean_translation(res), src
    return None, None

def translate_logic(query):
    raw = query.strip()
    if not raw:
        return {"translation": "", "source": ""}

    q_clean = clean_text(raw)
    if not q_clean:
        return {"translation": raw, "source": "Нет букв"}

    lang = detect_lang(raw)
    other_lang = "en" if lang == "ru" else "ru"

    # A: целая фраза
    for try_lang in (lang, other_lang):
        res, src = step_a(raw, try_lang)
        if res:
            return {"translation": clean_translation(res), "source": src}

    # Б: разложение по фразам
    words = q_clean.split()
    if len(words) > 1:
        for try_lang in (lang, other_lang):
            res, src = step_b(q_clean, try_lang)
            if res:
                return {"translation": clean_translation(res), "source": src}

    # Пословно
    final_words = []
    sources_used = set()

    for w in words:
        translated, src = _translate_one_word(w, lang)
        if translated:
            final_words.append(translated)
            sources_used.add(src)
        else:
            final_words.append(w)
            sources_used.add("Не найдено")

    warning = None
    if "Е: Поиск по похожести (Левенштейн)" in sources_used:
        warning = "Слово переведено по буквенному сходству."
    elif sources_used == {"Не найдено"}:
        warning = "Перевод не найден."

    return {
        "translation": clean_translation(" ".join(final_words)),
        "source": " + ".join(sources_used),
        "warning": warning,
    }

@app.route("/")
def index():
    return render_template_string(HTML)

@app.route("/api/translate", methods=["POST"])
def translate():
    if not IS_LOADED:
        return jsonify({
            "translation": "Ошибка",
            "source": "Сервер",
            "warning": "База не загрузилась.",
        })
    data = request.get_json(silent=True) or {}
    return jsonify(translate_logic(data.get("word", "")))

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))
