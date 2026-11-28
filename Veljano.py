from flask import Flask, render_template_string, request, jsonify
from difflib import get_close_matches
import re
import os
from dictionary import DICTIONARY

app = Flask(__name__)

FUZZY_CUTOFF = 0.6
MAX_SUGGESTIONS = 1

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
    display: flex;
    align-items: center;
    justify-content: center;
    padding: 20px;
  }
  .card {
    background: #fff;
    border-radius: 20px;
    padding: 40px;
    width: 100%;
    max-width: 480px;
    box-shadow: 0 20px 60px rgba(0,0,0,0.3);
  }
  h1 { font-size: 24px; color: #333; margin-bottom: 8px; text-align: center; }
  .subtitle { text-align: center; color: #888; font-size: 14px; margin-bottom: 28px; }
  label {
    display: block; font-size: 13px; color: #555; font-weight: 600;
    margin-bottom: 8px; text-transform: uppercase; letter-spacing: 0.5px;
  }
  input[type="text"] {
    width: 100%; padding: 14px 16px; font-size: 16px;
    border: 2px solid #e0e0e0; border-radius: 12px; outline: none;
    transition: border-color 0.2s;
  }
  input[type="text"]:focus { border-color: #667eea; }
  .btn-main {
    width: 100%; padding: 14px; margin-top: 16px; font-size: 16px; font-weight: 600;
    color: #fff; background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
    border: none; border-radius: 12px; cursor: pointer;
    transition: transform 0.1s, box-shadow 0.2s;
  }
  .btn-main:hover { box-shadow: 0 8px 20px rgba(102,126,234,0.4); }
  .btn-main:active { transform: scale(0.98); }
  .result {
    margin-top: 24px; padding: 20px; background: #f7f8ff;
    border-radius: 12px; min-height: 80px; display: none;
  }
  .result.show { display: block; animation: fadeIn 0.3s; }
  @keyframes fadeIn { from { opacity: 0; transform: translateY(8px);} to { opacity: 1; transform: translateY(0);} }
  .translation {
    font-size: 28px; font-weight: 700; color: #764ba2;
    margin-bottom: 8px; word-break: break-word;
  }
  .pronunciation { font-size: 16px; color: #888; font-style: italic; }
  .reverse-tag, .grammar-tag {
    display: inline-block; margin-top: 10px; font-size: 12px; font-weight: 600;
    color: #667eea; background: #eef0ff; border-radius: 8px; padding: 4px 10px;
  }
  .grammar-tag { color: #2f855a; background: #edf7ef; }
  .correction { margin-top: 12px; font-size: 13px; color: #555; }
  .correction b { color: #764ba2; }
  .correction s { color: #aaa; }
  .phrase-token { display: inline-block; margin: 0 8px 8px 0; vertical-align: top; }
  .phrase-unknown { color: #e53e3e; }
  .phrase-punct { color: #764ba2; }
  .error { color: #e53e3e; font-weight: 600; text-align: center; }
</style>
</head>
<body>
  <div class="card">
    <h1>🔤 Переводчик Veljano</h1>
    <p class="subtitle">Русский / English / 中文 → Вэльянский и обратно</p>

    <label for="word">Введите слово или фразу</label>
    <input type="text" id="word" placeholder="Например: Привет, hello или 你好" autocomplete="off" autofocus>

    <button type="button" class="btn-main" onclick="doTranslate()">Перевести</button>

    <div class="result" id="result"></div>
  </div>

<script>
  function escapeHtml(s) {
    return String(s).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  }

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
    if (p.punct) {
      return `<div class="phrase-token phrase-punct">${escapeHtml(p.token)}</div>`;
    }
    if (p.found) {
      const rev = p.reverse ? ' <span class="reverse-tag">обратный перевод</span>' : '';
      const gram = p.grammar ? ' <span class="grammar-tag">грамматика</span>' : '';
      return `<div class="phrase-token">
        <span class="translation">${escapeHtml(p.translation)}</span>${gram}${rev}
        <div class="pronunciation">[${escapeHtml(p.pronunciation)}]</div>
      </div>`;
    }
    return `<div class="phrase-token phrase-unknown">${escapeHtml(p.token)}</div>`;
  }

  function render(data) {
    if (data.mode === 'single') {
      if (!data.found) {
        return `<p class="error">Слово «${escapeHtml(data.word)}» пока нет в словаре 😔</p>`;
      }
      const rev = data.reverse ? '<span class="reverse-tag">обратный перевод</span>' : '';
      const gram = data.grammar ? '<span class="grammar-tag">грамматика</span>' : '';
      const fix = data.corrected_from
        ? `<div class="correction"><s>${escapeHtml(data.corrected_from)}</s> → переводим как <b>${escapeHtml(data.corrected_to)}</b></div>` : '';
      return `
        <div class="translation">${escapeHtml(data.translation)}</div>
        <div class="pronunciation">[${escapeHtml(data.pronunciation)}]</div>
        ${gram}${rev}${fix}`;
    }

    if (data.mode === 'phrase') {
      const tokens = data.parts.map(tokenHtml).join('');
      const fixes = data.parts.filter(p => p.found && p.corrected_from)
        .map(p => `<div class="correction"><s>${escapeHtml(p.corrected_from)}</s> → <b>${escapeHtml(p.corrected_to)}</b></div>`)
        .join('');
      if (data.found) return tokens + fixes;

      return tokens +
        `<div class="correction">Не знаю слов: ${data.parts.filter(p => !p.found && !p.punct).map(p => `«${escapeHtml(p.token)}»`).join(', ')}</div>`;
    }

    return '<p class="error">Что-то пошло не так</p>';
  }

  document.getElementById('word').addEventListener('keypress', function(e) {
    if (e.key === 'Enter') doTranslate();
  });
</script>
</body>
</html>
"""


def as_text(value):
    """Приводит translation к строке, даже если это список."""
    if isinstance(value, (list, tuple)):
        return " / ".join(str(x) for x in value)
    return str(value)


# ---------- Индексы (строятся один раз при старте) ----------

# Нормализованный словарь: "как" -> ("Как", {...})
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

PHRASE_INDEX = {}    # "как дела" -> оригинальный ключ
REVERSE_PHRASE = {}  # "Èjs veljanto" -> оригинальный ключ
for norm_key, (orig_key, entry) in NORM_DICT.items():
    if " " in norm_key:
        PHRASE_INDEX[norm_key] = orig_key
        t = as_text(entry.get("translation", "")).strip().lower()
        if t:
            REVERSE_PHRASE.setdefault(t, orig_key)

ALL_PHRASES = list(PHRASE_INDEX.keys())
ALL_REVERSE_PHRASES = list(REVERSE_PHRASE.keys())


# ---------- Грамматика ----------

def _grammar_token(entry, token):
    return {"token": token, "found": True, "punct": False, "reverse": False,
            "grammar": True, "corrected_from": None, "corrected_to": None,
            "translation": as_text(entry["translation"]),
            "pronunciation": entry.get("pronunciation", "")}


# Каждое правило — функция: принимает (токены, позиция i) и либо
# возвращает (часть ответа, сколько токенов съедено), либо None.
GRAMMAR_RULES = [
    def_ := None,  # placeholder, заменяется ниже
]
GRAMMAR_RULES = [
    # «это + слово» -> Èjz'll. Если после «это» ничего нет или стоит
    # пунктуация — правило не срабатывает, слово уходит в словарь.
    lambda tokens, i: (
        _grammar_token({"translation": "Èjz'll", "pronunciation": "[эйзль]"},
                       tokens[i]),
        1
    )
    if tokens[i].lower() == "это" and i + 1 < len(tokens)
       and not _is_punct_static(tokens[i + 1])
    else None,
]


def apply_grammar(tokens, i):
    """Пробует грамматические правила на позиции i. Возвращает (part, skip) или None."""
    for rule in GRAMMAR_RULES:
        result = rule(tokens, i)
        if result is not None:
            return result
    return None


# ---------- Поиск ----------

def best_match(word):
    """Одно лучшее совпадение по ключам, затем по вэльянским словам."""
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


def entry_part(entry, reverse, corrected_from=None, corrected_to=None, grammar=False):
    return {
        "found": True,
        "reverse": reverse,
        "grammar": grammar,
        "translation": as_text(entry["translation"]),
        "pronunciation": entry.get("pronunciation", ""),
        "corrected_from": corrected_from,
        "corrected_to": corrected_to,
    }


def single_entry(word):
    """Точное совпадение -> точный обратный перевод -> автозамена -> None."""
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


def _is_punct_static(token):
    return not re.search(r"[\w'’\-]", token, re.UNICODE)


def translate_phrase(word):
    """Перевод фразы: грамматика -> фразеологизмы -> слова -> автозамена фразы."""
    tokens = TOKEN_RE.findall(word)
    parts = []
    i = 0

    while i < len(tokens):
        if is_punct(tokens[i]):
            parts.append({"token": tokens[i], "found": True, "punct": True,
                          "translation": tokens[i], "reverse": False,
                          "grammar": False,
                          "corrected_from": None, "corrected_to": None,
                          "pronunciation": ""})
            i += 1
            continue

        # 0) Грамматические правила — раньше всего остального
        g = apply_grammar(tokens, i)
        if g is not None:
            parts.append(g[0])
            i += g[1]
            continue

        # Максимальная цепочка подряд идущих слов
        run_end = i
        while run_end < len(tokens) and not is_punct(tokens[run_end]):
            run_end += 1
        run = [t.lower() for t in tokens[i:run_end]]

        # 1) Фразеологизм: пробуем самые длинные сочетания первыми
        matched = False
        for length in range(len(run), 1, -1):
            cand = " ".join(run[:length])
            if cand in PHRASE_INDEX:
                orig_key = PHRASE_INDEX[cand]
                parts.append({**entry_part(DICTIONARY[orig_key], False),
                              "token": " ".join(tokens[i:i + length])})
                matched = True
                i += length
                break
            if cand in REVERSE_PHRASE:
                orig_key = REVERSE_PHRASE[cand]
                parts.append({**entry_part(DICTIONARY[orig_key], True),
                              "token": " ".join(tokens[i:i + length])})
                matched = True
                i += length
                break
        if matched:
            continue

        # 2) Перевод по одному слову (с автозаменой опечаток)
        found_any = False
        for k, w in enumerate(run):
            found, _ = single_entry(w)
            if found:
                parts.append({"token": tokens[i + k], **found})
                found_any = True
            else:
                parts.append({"token": tokens[i + k], "found": False,
                              "punct": False, "grammar": False,
                              "corrected_from": None,
                              "corrected_to": None, "reverse": False,
                              "translation": "", "pronunciation": ""})

        # 3) Если ни одно слово не нашлось — пробуем всю фразу целиком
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


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)
     
