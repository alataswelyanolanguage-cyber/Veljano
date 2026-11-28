from flask import Flask, render_template_string, request, jsonify
from collections import Counter, defaultdict
import urllib.request
import re
import os

from dictionary import DICTIONARY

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
  .tabs { display: flex; gap: 10px; margin-bottom: 10px; }
  .tab { flex: 1; padding: 10px; background: rgba(255,255,255,0.3); color: #fff; text-align: center; border-radius: 10px; cursor: pointer; font-weight: bold; }
  .tab.active { background: #fff; color: #764ba2; }
  .card { background: #fff; padding: 25px; border-radius: 15px; box-shadow: 0 10px 30px rgba(0,0,0,0.2); }
  input { width: 100%; padding: 14px; margin-bottom: 15px; border: 2px solid #e0e0e0; border-radius: 10px; font-size: 16px; outline: none; }
  input:focus { border-color: #667eea; }
  button { width: 100%; padding: 14px; background: linear-gradient(135deg, #667eea, #764ba2); color: #fff; border: none; border-radius: 10px; cursor: pointer; font-size: 16px; font-weight: bold; margin-bottom: 10px; }
  .result { margin-top: 15px; padding: 15px; background: #f7f8ff; border-radius: 10px; display: none; line-height: 1.5; }
  .result.show { display: block; }
  .word { font-size: 24px; font-weight: bold; color: #764ba2; }
  .source { font-size: 12px; color: #888; margin-top: 5px; font-style: italic; }
  pre { background: #222; color: #eee; padding: 10px; border-radius: 8px; overflow-x: auto; font-size: 12px; }
  .hidden { display: none; }
</style>
</head>
<body>
<div class="wrap">
  <div class="tabs">
    <div class="tab active" onclick="switchTab(0)">Переводчик</div>
    <div class="tab" onclick="switchTab(1)">Загрузка текстов</div>
  </div>
  <div class="card" id="tab0">
    <h2 style="margin-top:0; color:#333;">Нейро-переводчик</h2>
    <input type="text" id="word" placeholder="Введите слово или фразу..." onkeypress="if(event.key==='Enter') doTranslate()">
    <button onclick="doTranslate()">Перевести</button>
    <div class="result" id="result"></div>
  </div>
  <div class="card hidden" id="tab1">
    <h2 style="margin-top:0; color:#333;">База знаний</h2>
    <p style="color:#666; font-size:14px;">Загрузите тексты, чтобы переводчик стал умнее.</p>
    <button onclick="loadCorpus()">1. Скачать тексты</button>
    <button onclick="runAnalysis()">2. Показать статистику</button>
    <div id="status" style="margin:10px 0; font-size:14px; color:#333;"></div>
    <pre class="hidden" id="report"></pre>
  </div>
</div>
<script>
  function switchTab(i) {
    document.querySelectorAll('.tab').forEach((t, idx) => t.classList.toggle('active', i === idx));
    document.getElementById('tab0').classList.toggle('hidden', i !== 0);
    document.getElementById('tab1').classList.toggle('hidden', i !== 1);
  }
  async function doTranslate() {
    const w = document.getElementById('word').value;
    if(!w.trim()) return;
    const res = document.getElementById('result');
    res.className = 'result show';
    res.innerHTML = 'Думаю...';
    const r = await fetch('/api/translate', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({word:w})});
    const d = await r.json();
    res.innerHTML = `<div class="word">${d.translation}</div>
                     <div class="source">Источник: ${d.source}</div>`;
  }
  async function loadCorpus() {
    document.getElementById('status').innerText = 'Загрузка...';
    const r = await fetch('/api/corpus/load', {method:'POST'});
    const d = await r.json();
    document.getElementById('status').innerText = `Успешно! Файлов: ${d.files_loaded}, Блоков: ${d.blocks}`;
  }
  async function runAnalysis() {
    document.getElementById('status').innerText = 'Анализ...';
    const r = await fetch('/api/corpus/analyze', {method:'POST'});
    const d = await r.json();
    if (!d.ok) { document.getElementById('status').innerText = d.error; return; }
    document.getElementById('status').innerText = 'Готово';
    const rep = document.getElementById('report');
    rep.innerText = d.report;
    rep.classList.remove('hidden');
  }
</script>
</body>
</html>
"""

# ─────────────────────────── БАЗА ЗНАНИЙ ───────────────────────────
CORPUS_BLOCKS = []
# слово → Counter(форма в вэльянском → частота)
CORPUS_VOCAB = defaultdict(Counter)
# точные фразы (нижний регистр, без пунктуации) → перевод
CORPUS_PHRASES = {}
# n-граммы (2 и 3 слова) для контекстного перевода:
# (ru_w1, ru_w2) → Counter(vel_w1 + " " + vel_w2)
CORPUS_NGRAMS = defaultdict(Counter)
# «позиционная память»: для русского слова храним пары (ru-сосед слева, vel-слово, ru-сосед справа)
CORPUS_CONTEXT = defaultdict(list)


def _norm_ru(text: str) -> str:
    """Нормализация русского текста: нижний регистр, только буквы/пробелы."""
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
    """
    Возвращает список пар (ru_word, vel_word) для одного блока.
    Если длины равны — прямая пара.
    Если нет — жадное выравнивание по нормализованной длине,
    чтобы не терять слова (простое приближение).
    """
    if len(ru_words) == len(vel_words):
        return list(zip(ru_words, vel_words))
    pairs = []
    if not ru_words or not vel_words:
        return pairs
    # жадное выравнивание по позициям
    i = j = 0
    while i < len(ru_words) and j < len(vel_words):
        # сдвигаем пропорционально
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


def load_corpus():
    global CORPUS_BLOCKS, CORPUS_VOCAB, CORPUS_PHRASES, CORPUS_NGRAMS, CORPUS_CONTEXT
    CORPUS_BLOCKS = []
    CORPUS_VOCAB = defaultdict(Counter)
    CORPUS_PHRASES = {}
    CORPUS_NGRAMS = defaultdict(Counter)
    CORPUS_CONTEXT = defaultdict(list)
    loaded = 0

    for url in CORPUS_URLS:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            text = urllib.request.urlopen(req, timeout=15).read().decode("utf-8", "replace")
            blocks = parse_corpus_text(text)
            loaded += 1
            for b in blocks:
                CORPUS_BLOCKS.append(b)
                ru_clean = _norm_ru(b["ru"])
                vel_clean = b["vel"].strip()
                if not ru_clean or not vel_clean:
                    continue

                # 1) целая фраза
                CORPUS_PHRASES[ru_clean] = vel_clean

                # 2) слова
                ru_words = ru_clean.split()
                vel_words = vel_clean.split()
                pairs = _align_words(ru_words, vel_words)

                # одиночные слова
                for rw, vw in pairs:
                    if rw and vw:
                        CORPUS_VOCAB[rw][vw] += 1

                # 3) контекст (левое/правое окружение) — ключ: (rw, left, right)
                for k, (rw, vw) in enumerate(pairs):
                    if not rw or not vw:
                        continue
                    left = pairs[k - 1][0] if k > 0 else ""
                    right = pairs[k + 1][0] if k + 1 < len(pairs) else ""
                    CORPUS_CONTEXT[rw].append((left, right, vw))

                # 4) биграммы и триграммы (для контекстного перевода фраз)
                for n in (2, 3):
                    for k in range(0, len(ru_words) - n + 1):
                        ru_ng = tuple(ru_words[k:k + n])
                        # берём соответствующие вэльянские слова из pairs (по ru-слову)
                        vel_ng = []
                        ok = True
                        for rw in ru_ng:
                            # ищем первое вхождение rw в парах, начиная с k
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
            print("Ошибка загрузки:", e)

    return loaded, len(CORPUS_BLOCKS)


# ─────────────────────────── ПЕРЕВОДЧИК ───────────────────────────
def _dict_lookup(word: str):
    """Поиск в dictionary.py: прямое совпадение, потом без регистра/пунктуации."""
    if word in DICTIONARY:
        entry = DICTIONARY[word]
        return entry["translation"] if isinstance(entry, dict) else entry
    low = word.lower()
    for key, val in DICTIONARY.items():
        if key.lower() == low:
            return val["translation"] if isinstance(val, dict) else val
    return None


def translate_logic(query):
    raw = query.strip()
    if not raw:
        return {"translation": "", "source": ""}

    q_clean = _norm_ru(raw)
    if not q_clean:
        return {"translation": raw, "source": "Нет букв"}

    # ── 1. Одно слово ──────────────────────────────────────────────
    words = q_clean.split()
    if len(words) == 1:
        w = words[0]
        # 1a. dictionary.py
        d = _dict_lookup(w)
        if d:
            return {"translation": d, "source": "Словарь (dictionary.py)"}
        # 1b. самый частый вариант из корпуса
        if w in CORPUS_VOCAB and CORPUS_VOCAB[w]:
            best, cnt = CORPUS_VOCAB[w].most_common(1)[0]
            return {"translation": best, "source": f"Тексты (частотность: {cnt})"}
        return {"translation": "Не найдено", "source": "Нет данных"}

    # ── 2. Точная фраза ───────────────────────────────────────────
    if q_clean in CORPUS_PHRASES:
        return {"translation": CORPUS_PHRASES[q_clean],
                "source": "База текстов (точная фраза)"}

    # ── 3. Фраза: проходим по n-граммам (жадно, сначала длинные) ─
    result_tokens = []
    i = 0
    n_words = len(words)
    used_ngram = False

    while i < n_words:
        matched = False
        # пробуем 3-грамму, потом 2-грамму, потом слово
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

        # одиночное слово
        w = words[i]
        d = _dict_lookup(w)
        if d:
            result_tokens.append(d)
        elif w in CORPUS_VOCAB and CORPUS_VOCAB[w]:
            result_tokens.append(CORPUS_VOCAB[w].most_common(1)[0][0])
        else:
            # пробуем найти форму по контексту (соседние русские слова)
            left = words[i - 1] if i > 0 else ""
            right = words[i + 1] if i + 1 < n_words else ""
            form = None
            if w in CORPUS_CONTEXT:
                # ищем точное совпадение контекста
                for l, r, vw in CORPUS_CONTEXT[w]:
                    if l == left and r == right:
                        form = vw
                        break
                if form is None:
                    for l, r, vw in CORPUS_CONTEXT[w]:
                        if l == left or r == right:
                            form = vw
                            break
                if form is None:
                    form = CORPUS_VOCAB[w].most_common(1)[0][0]
            if form:
                result_tokens.append(form)
            else:
                result_tokens.append(w)  # оставляем как есть
        i += 1

    source = "Смешанный анализ (n-граммы корпуса + словарь)"
    if not used_ngram:
        source = "Смешанный анализ (словарь + частотность корпуса)"
    return {"translation": " ".join(result_tokens), "source": source}


@app.route("/")
def index():
    return render_template_string(HTML)


@app.route("/api/translate", methods=["POST"])
def translate():
    data = request.get_json(silent=True) or {}
    return jsonify(translate_logic(data.get("word", "")))


@app.route("/api/corpus/load", methods=["POST"])
def corpus_load():
    loaded, blocks = load_corpus()
    return jsonify({"files_loaded": loaded, "blocks": blocks})


@app.route("/api/corpus/analyze", methods=["POST"])
def corpus_analyze():
    if not CORPUS_BLOCKS:
        return jsonify({"ok": False, "error": "Сначала загрузите тексты"})
    report = f"--- СТАТИСТИКА ---\nБлоков: {len(CORPUS_BLOCKS)}\n"
    report += f"Слов в словаре корпуса: {len(CORPUS_VOCAB)}\n"
    report += f"n-грамм (2-3 слова): {len(CORPUS_NGRAMS)}\n\n"
    report += "--- ИЗУЧЕННЫЕ СЛОВА (топ-20) ---\n"
    for ru_word, vel_counter in list(CORPUS_VOCAB.items())[:20]:
        best_vel = vel_counter.most_common(1)[0][0]
        report += f"{ru_word} -> {best_vel}\n"
    return jsonify({"ok": True, "report": report})


if __name__ == "__main__":
    load_corpus()
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))
