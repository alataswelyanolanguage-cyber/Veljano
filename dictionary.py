from flask import Flask, render_template_string, request, jsonify
from difflib import get_close_matches
from collections import Counter, defaultdict
from urllib.request import urlopen, Request
from urllib.error import URLError
import re
import os
import json

from dictionary import DICTIONARY

app = Flask(__name__)

FUZZY_CUTOFF = 0.6

# ============================================================
#  >>> СЮДА ВСТАВЛЯЙТЕ RAW-ССЫЛКИ НА ФАЙЛЫ КОРПУСА <<<
# ============================================================
CORPUS_URLS = [
    # "https://raw.githubusercontent.com/user/repo/main/corpus1.txt",
]
# ============================================================

# ---------------------- HTML ----------------------

HTML = r"""
<!DOCTYPE html>
<html lang="ru">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Переводчик — Вэльянский язык</title>
<style>
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body {
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
    min-height: 100vh;
    display: flex; align-items: flex-start; justify-content: center;
    padding: 20px;
  }
  .wrap { width: 100%; max-width: 820px; }
  .tabs { display: flex; gap: 8px; margin-bottom: 14px; }
  .tab {
    flex: 1; padding: 12px; text-align: center; cursor: pointer;
    background: rgba(255,255,255,0.25); color: #fff; font-weight: 600;
    border-radius: 12px; user-select: none; transition: background 0.2s;
  }
  .tab.active { background: #fff; color: #764ba2; }
  .card {
    background: #fff; border-radius: 20px; padding: 32px;
    box-shadow: 0 20px 60px rgba(0,0,0,0.3);
  }
  h1 { font-size: 22px; color: #333; margin-bottom: 8px; text-align: center; }
  .subtitle { text-align: center; color: #888; font-size: 13px; margin-bottom: 24px; }
  label {
    display: block; font-size: 12px; color: #555; font-weight: 600;
    margin-bottom: 6px; text-transform: uppercase; letter-spacing: 0.5px;
  }
  input[type="text"] {
    width: 100%; padding: 13px 15px; font-size: 15px;
    border: 2px solid #e0e0e0; border-radius: 12px; outline: none;
  }
  input[type="text"]:focus { border-color: #667eea; }
  .btn-main, .btn-sec {
    padding: 12px 16px; font-size: 15px; font-weight: 600; border-radius: 12px;
    border: none; cursor: pointer; transition: transform 0.1s;
  }
  .btn-main {
    width: 100%; margin-top: 14px; color: #fff;
    background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
  }
  .btn-sec {
    background: #eef0ff; color: #667eea; margin-right: 8px;
  }
  .btn-main:active, .btn-sec:active { transform: scale(0.98); }
  .result {
    margin-top: 20px; padding: 18px; background: #f7f8ff;
    border-radius: 12px; min-height: 60px; display: none;
  }
  .result.show { display: block; }
  .translation { font-size: 24px; font-weight: 700; color: #764ba2; word-break: break-word; }
  .pronunciation { font-size: 15px; color: #888; font-style: italic; }
  .reverse-tag {
    display: inline-block; margin-top: 8px; font-size: 11px; font-weight: 600;
    color: #667eea; background: #eef0ff; border-radius: 8px; padding: 3px 9px;
  }
  .correction { margin-top: 10px; font-size: 12px; color: #555; }
  .correction b { color: #764ba2; }
  .correction s { color: #aaa; }
  .phrase-token { display: inline-block; margin: 0 8px 8px 0; vertical-align: top; }
  .phrase-unknown { color: #e53e3e; }
  .phrase-punct { color: #764ba2; }
  .error { color: #e53e3e; font-weight: 600; text-align: center; }
  pre.report {
    background: #1e1e2e; color: #cdd6f4; padding: 14px; border-radius: 10px;
    font-size: 12px; overflow-x: auto; max-height: 480px; white-space: pre-wrap;
  }
  .hidden { display: none; }
  .row { display: flex; gap: 8px; margin-top: 10px; flex-wrap: wrap; }
</style>
</head>
<body>
<div class="wrap">
  <div class="tabs">
    <div class="tab active" onclick="switchTab('translate')">🔤 Переводчик</div>
    <div class="tab" onclick="switchTab('corpus')">📚 Корпус</div>
  </div>

  <!-- ВКЛАДКА ПЕРЕВОДЧИКА -->
  <div class="card" id="tab-translate">
    <h1>🔤 Переводчик Veljano</h1>
    <p class="subtitle">Русский / English / 中文 → Вэльянский и обратно</p>

    <label for="word">Введите слово или фразу</label>
    <input type="text" id="word" placeholder="Например: Привет, hello или 你好" autocomplete="off" autofocus>
    <button type="button" class="btn-main" onclick="doTranslate()">Перевести</button>
    <div class="result" id="result"></div>
  </div>

  <!-- ВКЛАДКА КОРПУСА -->
  <div class="card hidden" id="tab-corpus">
    <h1>📚 Анализ корпуса</h1>
    <p class="subtitle">Загрузка файлов с GitHub и сопоставление ru ↔ Vel</p>

    <div id="corpus-status" class="correction">Файлов в конфиге: <b id="url-count">?</b></div>

    <div class="row">
      <button class="btn-sec" onclick="loadCorpus()">⬇ Загрузить корпус</button>
      <button class="btn-sec" onclick="runAnalysis()">🔎 Анализ</button>
    </div>

    <div class="result show" id="corpus-result" style="margin-top:16px;">
      <div id="corpus-info" class="correction">Пока ничего не загружено.</div>
      <pre class="report hidden" id="corpus-report"></pre>
    </div>
  </div>
</div>

<script>
  // ---------- Переключение вкладок ----------
  function switchTab(name) {
    document.querySelectorAll('.tab').forEach((t, i) => {
      t.classList.toggle('active',
        (name === 'translate' && i === 0) || (name === 'corpus' && i === 1));
    });
    document.getElementById('tab-translate').classList.toggle('hidden', name !== 'translate');
    document.getElementById('tab-corpus').classList.toggle('hidden', name !== 'corpus');
  }

  function escapeHtml(s) {
    return String(s).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  }

  // ---------- Переводчик ----------
  async function doTranslate() {
    const input = document.getElementById('word');
    const result = document.getElementById('result');
    const word = input.value.trim();
    if (!word) {
      result.className = 'result show';
      result.innerHTML = '<p class="error">Введите слово</p>';
      return;
    }
    try {
      const res = await fetch('/api/translate', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({word: word})
      });
      const data = await res.json();
      result.className = 'result show';
      result.innerHTML = render(data);
    } catch (e) {
      result.className = 'result show';
      result.innerHTML = '<p class="error">Ошибка соединения</p>';
    }
  }

  function tokenHtml(p) {
    if (p.punct) return `<div class="phrase-token phrase-punct">${escapeHtml(p.token)}</div>`;
    if (p.found) {
      const rev = p.reverse ? ' <span class="reverse-tag">обратный перевод</span>' : '';
      return `<div class="phrase-token">
        <span class="translation">${escapeHtml(p.translation)}</span>${rev}
        <div class="pronunciation">[${escapeHtml(p.pronunciation)}]</div></div>`;
    }
    return `<div class="phrase-token phrase-unknown">${escapeHtml(p.token)}</div>`;
  }

  function render(data) {
    if (data.mode === 'single') {
      if (!data.found) return `<p class="error">Слово «${escapeHtml(data.word)}» пока нет в словаре 😔</p>`;
      const rev = data.reverse ? '<span class="reverse-tag">обратный перевод</span>' : '';
      const fix = data.corrected_from
        ? `<div class="correction"><s>${escapeHtml(data.corrected_from)}</s> → <b>${escapeHtml(data.corrected_to)}</b></div>` : '';
      return `<div class="translation">${escapeHtml(data.translation)}</div>
        <div class="pronunciation">[${escapeHtml(data.pronunciation)}]</div>${rev}${fix}`;
    }
    if (data.mode === 'phrase') {
      const tokens = data.parts.map(tokenHtml).join('');
      const fixes = data.parts.filter(p => p.found && p.corrected_from)
        .map(p => `<div class="correction"><s>${escapeHtml(p.corrected_from)}</s> → <b>${escapeHtml(p.corrected_to)}</b></div>`).join('');
      if (data.found) return tokens + fixes;
      return tokens + `<div class="correction">Не знаю слов: ${data.parts.filter(p => !p.found && !p.punct).map(p => `«${escapeHtml(p.token)}»`).join(', ')}</div>`;
    }
    return '<p class="error">Что-то пошло не так</p>';
  }

  document.getElementById('word').addEventListener('keypress', e => {
    if (e.key === 'Enter') doTranslate();
  });

  // ---------- Корпус ----------
  async function loadCorpus() {
    const info = document.getElementById('corpus-info');
    const report = document.getElementById('corpus-report');
    info.textContent = 'Загрузка...';
    report.classList.add('hidden');
    try {
      const res = await fetch('/api/corpus/load', {method: 'POST'});
      const data = await res.json();
      info.innerHTML = `Загружено файлов: <b>${data.files_loaded}</b>, блоков: <b>${data.blocks}</b>.`;
      document.getElementById('url-count').textContent = data.urls_total;
    } catch (e) {
      info.innerHTML = '<span class="error">Ошибка загрузки</span>';
    }
  }

  async function runAnalysis() {
    const info = document.getElementById('corpus-info');
    const report = document.getElementById('corpus-report');
    info.textContent = 'Анализ...';
    try {
      const res = await fetch('/api/corpus/analyze', {method: 'POST'});
      const data = await res.json();
      if (!data.ok) {
        info.innerHTML = `<span class="error">${escapeHtml(data.error || 'Ошибка')}</span>`;
        return;
      }
      info.innerHTML = 'Анализ готов.';
      report.textContent = data.report;
      report.classList.remove('hidden');
    } catch (e) {
      info.innerHTML = '<span class="error">Ошибка соединения</span>';
    }
  }

  // при старте узнаём, сколько ссылок в конфиге
  fetch('/api/corpus/config').then(r => r.json()).then(d => {
    document.getElementById('url-count').textContent = d.urls_total;
  });
</script>
</body>
</html>
"""


# ============================================================
#  БАЗОВЫЕ ФУНКЦИИ (переводчик) — как в оригинале
# ============================================================

def as_text(value):
    if isinstance(value, (list, tuple)):
        return " / ".join(str(x) for x in value)
    return str(value)


NORM_DICT = {}
for key, entry in DICTIONARY.items():
    norm = " ".join(key.strip().lower().split())
    if norm:
        NORM_DICT[norm] = (key, entry)

ALL_KEYS = list(NORM_DICT.keys())

REVERSE_INDEX = {}
for norm_key, (orig_key, entry) in NORM_DICT.items():
    if " " not in norm_key:
        t = as_text(entry.get("translation", "")).strip().lower()
        if t:
            REVERSE_INDEX.setdefault(t, orig_key)

ALL_TRANSLATIONS = list(REVERSE_INDEX.keys())

PHRASE_INDEX = {}
REVERSE_PHRASE = {}
for norm_key, (orig_key, entry) in NORM_DICT.items():
    if " " in norm_key:
        PHRASE_INDEX[norm_key] = orig_key
        t = as_text(entry.get("translation", "")).strip().lower()
        if t:
            REVERSE_PHRASE.setdefault(t, orig_key)

ALL_PHRASES = list(PHRASE_INDEX.keys())
ALL_REVERSE_PHRASES = list(REVERSE_PHRASE.keys())


def best_match(word):
    m = get_close_matches(word, ALL_KEYS, n=1, cutoff=FUZZY_CUTOFF)
    if m:
        return NORM_DICT[m[0]][0], False
    m = get_close_matches(word, ALL_TRANSLATIONS, n=1, cutoff=FUZZY_CUTOFF)
    if m:
        return REVERSE_INDEX[m[0]], True
    return None, False


def best_phrase_match(phrase):
    m = get_close_matches(phrase, ALL_PHRASES, n=1, cutoff=FUZZY_CUTOFF)
    if m:
        return PHRASE_INDEX[m[0]], False
    m = get_close_matches(phrase, ALL_REVERSE_PHRASES, n=1, cutoff=FUZZY_CUTOFF)
    if m:
        return REVERSE_PHRASE[m[0]], True
    return None, False


def entry_part(entry, reverse, corrected_from=None, corrected_to=None):
    return {
        "found": True,
        "reverse": reverse,
        "translation": as_text(entry["translation"]),
        "pronunciation": entry.get("pronunciation", ""),
        "corrected_from": corrected_from,
        "corrected_to": corrected_to,
    }


def single_entry(word):
    if word in NORM_DICT:
        orig_key, entry = NORM_DICT[word]
        return entry_part(entry, False), True
    if word in REVERSE_INDEX:
        orig_key = REVERSE_INDEX[word]
        return entry_part(DICTIONARY[orig_key], True), True
    match, was_reverse = best_match(word)
    if match:
        return entry_part(DICTIONARY[match], was_reverse,
                          corrected_from=word, corrected_to=match), False
    return None, False


TOKEN_RE = re.compile(r"[\w'’\-]+|[^\w\s]", re.UNICODE)


def is_punct(token):
    return not re.search(r"[\w'’\-]", token, re.UNICODE)


ETOT = "Èjz'll"
ETOT_PRON = "ɛjzl̩"


def grammar_etot(tokens, i):
    if tokens[i].lower() != "это":
        return None
    if i + 1 >= len(tokens) or is_punct(tokens[i + 1]):
        return None
    next_found, _ = single_entry(tokens[i + 1].lower())
    if not next_found:
        return None
    pron = ETOT_PRON
    next_pron = (next_found.get("pronunciation") or "").strip("[]")
    if next_pron:
        pron = f"{ETOT_PRON} {next_pron}"
    return ({
        "token": " ".join(tokens[i:i + 2]),
        "found": True, "punct": False, "reverse": False,
        "translation": f"{ETOT} {next_found['translation']}",
        "pronunciation": pron,
        "corrected_from": None, "corrected_to": None,
    }, 2)


def apply_grammar(tokens, i):
    result = grammar_etot(tokens, i)
    if result is not None:
        return result
    return None


def translate_phrase(word):
    tokens = TOKEN_RE.findall(word)
    parts = []
    i = 0
    while i < len(tokens):
        if is_punct(tokens[i]):
            parts.append({"token": tokens[i], "found": True, "punct": True,
                          "translation": tokens[i], "reverse": False,
                          "corrected_from": None, "corrected_to": None,
                          "pronunciation": ""})
            i += 1
            continue
        g = apply_grammar(tokens, i)
        if g is not None:
            parts.append(g[0]); i += g[1]; continue
        run_end = i
        while run_end < len(tokens) and not is_punct(tokens[run_end]):
            run_end += 1
        run = [t.lower() for t in tokens[i:run_end]]
        matched = False
        for length in range(len(run), 1, -1):
            cand = " ".join(run[:length])
            if cand in PHRASE_INDEX:
                orig_key = PHRASE_INDEX[cand]
                parts.append({**entry_part(DICTIONARY[orig_key], False),
                              "token": " ".join(tokens[i:i + length])})
                matched = True; i += length; break
            if cand in REVERSE_PHRASE:
                orig_key = REVERSE_PHRASE[cand]
                parts.append({**entry_part(DICTIONARY[orig_key], True),
                              "token": " ".join(tokens[i:i + length])})
                matched = True; i += length; break
        if matched:
            continue
        found_any = False
        for k, w in enumerate(run):
            found, _ = single_entry(w)
            if found:
                parts.append({"token": tokens[i + k], **found}); found_any = True
            else:
                parts.append({"token": tokens[i + k], "found": False,
                              "punct": False, "corrected_from": None,
                              "corrected_to": None, "reverse": False,
                              "translation": "", "pronunciation": ""})
        if not found_any and len(run) >= 2:
            match, rev = best_phrase_match(" ".join(run))
            if match:
                del parts[-len(run):]
                parts.append({**entry_part(DICTIONARY[match], rev,
                                           corrected_from=" ".join(run),
                                           corrected_to=match),
                              "token": " ".join(tokens[i:run_end])})
        i = run_end
    all_found = all(p["found"] for p in parts)
    return {"found": all_found, "mode": "phrase", "parts": parts}


# ============================================================
#  ПАРСЕР КОРПУСА
# ============================================================

BLOCK_RE = re.compile(r"^\s*(\d+)\)\s*$", re.MULTILINE)
FIELD_RE = re.compile(r"^\s*(ru|vel|engl|eng|en)\s*:\s*(.*)$", re.IGNORECASE)


def parse_corpus_text(text):
    """Разбирает текст в список блоков:
    [{"id": 1, "ru": "...", "vel": "...", "eng": "..."}, ...]
    """
    blocks = []
    # разбиваем по маркерам "1)", "2)" и т.д. в начале строки
    positions = [(m.group(1), m.start(), m.end()) for m in BLOCK_RE.finditer(text)]
    for idx, (num, _start, body_start) in enumerate(positions):
        body_end = positions[idx + 1][1] if idx + 1 < len(positions) else len(text)
        body = text[body_start:body_end]
        block = {"id": int(num), "ru": "", "vel": "", "eng": ""}
        for line in body.splitlines():
            m = FIELD_RE.match(line)
            if not m:
                continue
            key = m.group(1).lower()
            if key in ("engl", "eng", "en"):
                key = "eng"
            if key == "vel":
                key = "vel"
            if key in ("ru", "vel", "eng"):
                block[key] = (block[key] + " " + m.group(2).strip()).strip()
        if block["ru"] or block["vel"]:
            blocks.append(block)
    return blocks


def fetch_url(url):
    req = Request(url, headers={"User-Agent": "VeljanoCorpusBot/1.0"})
    with urlopen(req, timeout=20) as r:
        return r.read().decode("utf-8", errors="replace")


# хранилище корпуса в памяти
CORPUS = {"blocks": [], "files_loaded": 0}


def load_corpus():
    all_blocks = []
    loaded = 0
    for url in CORPUS_URLS:
        try:
            text = fetch_url(url)
            blocks = parse_corpus_text(text)
            for b in blocks:
                b["source"] = url
            all_blocks.extend(blocks)
            loaded += 1
        except (URLError, Exception):
            continue
    CORPUS["blocks"] = all_blocks
    CORPUS["files_loaded"] = loaded
    return loaded, len(all_blocks)


# ============================================================
#  АНАЛИЗ КОРПУСА
# ============================================================

WORD_RE = re.compile(r"[\w'’\-]+", re.UNICODE)


def tokens_of(text):
    return [w.lower() for w in WORD_RE.findall(text)]


def analyze_corpus():
    """Возвращает словарь с результатами анализа."""
    blocks = CORPUS["blocks"]
    if not blocks:
        return None

    # 1) Частота
    ru_freq = Counter()
    vel_freq = Counter()
    eng_freq = Counter()
    for b in blocks:
        ru_freq.update(tokens_of(b["ru"]))
        vel_freq.update(tokens_of(b["vel"]))
        eng_freq.update(tokens_of(b["eng"]))

    # 2) Примерное место в тексте — позиция блока
    #    (индекс блока среди всех блоков, где встречается слово)
    ru_positions = defaultdict(list)
    vel_positions = defaultdict(list)
    for i, b in enumerate(blocks):
        for w in set(tokens_of(b["ru"])):
            ru_positions[w].append(i)
        for w in set(tokens_of(b["vel"])):
            vel_positions[w].append(i)

    # 3) Сопоставление ru ↔ Vel по блокам
    #    собираем пары (ru_слово, vel_слово), которые встречаются в одном блоке
    cooccur = Counter()
    for b in blocks:
        ru_words = set(tokens_of(b["ru"]))
        vel_words = set(tokens_of(b["vel"]))
        for rw in ru_words:
            for vw in vel_words:
                cooccur[(rw, vw)] += 1

    # слово ↔ слово: самое частое вэльянское для русского
    ru_to_vel = defaultdict(Counter)
    for (rw, vw), cnt in cooccur.items():
        ru_to_vel[rw][vw] = cnt
    ru_best_vel = {rw: c.most_common(1)[0][0] for rw, c in ru_to_vel.items()}

    # 4) Закономерности во фразах
    #    Смотрим, какие пары (ru_биграмма → vel_биграмма) повторяются в блоках
    ru_bigrams = Counter()
    vel_bigrams = Counter()
    bigram_pairs = Counter()
    for b in blocks:
        rt = tokens_of(b["ru"])
        vt = tokens_of(b["vel"])
        for j in range(len(rt) - 1):
            ru_bigrams[(rt[j], rt[j + 1])] += 1
        for j in range(len(vt) - 1):
            vel_bigrams[(vt[j], vt[j + 1])] += 1
        # пары биграмм, если длины близки
        if len(rt) >= 2 and len(vt) >= 2:
            rb = " ".join(rt)
            vb = " ".join(vt)
            bigram_pairs[(rb, vb)] += 1

    # 5) Запоминаем фразы из текста
    phrases = []
    for b in blocks:
        phrases.append({
            "id": b["id"],
            "ru": b["ru"],
            "vel": b["vel"],
            "eng": b["eng"],
        })

    return {
        "blocks": len(blocks),
        "ru_freq": ru_freq.most_common(25),
        "vel_freq": vel_freq.most_common(25),
        "eng_freq": eng_freq.most_common(15),
        "ru_positions": {k: v for k, v in list(ru_positions.items())[:30]},
        "vel_positions": {k: v for k, v in list(vel_positions.items())[:30]},
        "ru_best_vel": dict(list(ru_best_vel.items())[:40]),
        "ru_bigrams": ru_bigrams.most_common(15),
        "vel_bigrams": vel_bigrams.most_common(15),
        "bigram_pairs": bigram_pairs.most_common(10),
        "phrases": phrases[:50],
    }


def format_report(res):
    lines = []
    lines.append("=" * 60)
    lines.append(f"БЛОКОВ В КОРПУСЕ: {res['blocks']}")
    lines.append("=" * 60)

    lines.append("\n--- 1) ЧАСТОТА (топ) ---")
    lines.append("RU:")
    for w, c in res["ru_freq"]:
        lines.append(f"  {w:<20} {c}")
    lines.append("VEL:")
    for w, c in res["vel_freq"]:
        lines.append(f"  {w:<20} {c}")
    lines.append("ENG:")
    for w, c in res["eng_freq"]:
        lines.append(f"  {w:<20} {c}")

    lines.append("\n--- 2) МЕСТО В ТЕКСТЕ (индексы блоков) ---")
    for w in list(res["ru_positions"])[:15]:
        lines.append(f"  RU '{w}': блоки {res['ru_positions'][w]}")
    for w in list(res["vel_positions"])[:15]:
        lines.append(f"  VEL '{w}': блоки {res['vel_positions'][w]}")

    lines.append("\n--- 3) СЛОВО ↔ СЛОВО (по совместной встречаемости) ---")
    for rw, vw in res["ru_best_vel"].items():
        lines.append(f"  {rw:<15} → {vw}")

    lines.append("\n--- 4) БИГРАММЫ (закономерности во фразах) ---")
    lines.append("RU биграммы:")
    for bg, c in res["ru_bigrams"]:
        lines.append(f"  {' '.join(bg):<30} {c}")
    lines.append("VEL биграммы:")
    for bg, c in res["vel_bigrams"]:
        lines.append(f"  {' '.join(bg):<30} {c}")
    lines.append("Пары фраз (ru → vel), встречающиеся ≥ 1 раз:")
    for (rb, vb), c in res["bigram_pairs"]:
        lines.append(f"  {rb}  →  {vb}   (×{c})")

    lines.append("\n--- 5) ЗАПОМНЕННЫЕ ФРАЗЫ (первые 20) ---")
    for p in res["phrases"][:20]:
        lines.append(f"  #{p['id']}")
        lines.append(f"    ru:  {p['ru']}")
        lines.append(f"    vel: {p['vel']}")
        if p["eng"]:
            lines.append(f"    eng: {p['eng']}")
    return "\n".join(lines)


# ============================================================
#  ROUTES
# ============================================================

@app.route("/")
def index():
    return render_template_string(HTML)


@app.route("/api/translate", methods=["POST"])
def translate():
    data = request.get_json(silent=True) or {}
    raw = (data.get("word") or "").strip()
    word = raw.lower()
    if not word:
        return jsonify({"found": False, "word": ""})
    if len(TOKEN_RE.findall(word)) > 1:
        return jsonify(translate_phrase(word))
    found, _ = single_entry(word)
    if found:
        return jsonify({"mode": "single", **found})
    return jsonify({"found": False, "mode": "single", "word": word})


@app.route("/api/corpus/config")
def corpus_config():
    return jsonify({"urls_total": len(CORPUS_URLS)})


@app.route("/api/corpus/load", methods=["POST"])
def corpus_load():
    loaded, blocks = load_corpus()
    return jsonify({
        "files_loaded": loaded,
        "blocks": blocks,
        "urls_total": len(CORPUS_URLS),
    })


@app.route("/api/corpus/analyze", methods=["POST"])
def corpus_analyze():
    try:
        res = analyze_corpus()
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)})
    if res is None:
        return jsonify({"ok": False, "error": "Корпус пуст. Сначала загрузите файлы."})
    return jsonify({"ok": True, "report": format_report(res)})


if __name__ == "__main__":
    # при желании можно автозагрузить корпус при старте:
    # if CORPUS_URLS: load_corpus()
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)
