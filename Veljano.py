from flask import Flask, render_template_string, request, jsonify
from difflib import get_close_matches
import re
import os
from dictionary import DICTIONARY

app = Flask(__name__)

FUZZY_CUTOFF = 0.6    # порог для автозамены: 1.0 — только точные совпадения
MAX_SUGGESTIONS = 1   # автоисправление берёт ОДНО лучшее совпадение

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
  h1 {
    font-size: 24px;
    color: #333;
    margin-bottom: 8px;
    text-align: center;
  }
  .subtitle {
    text-align: center;
    color: #888;
    font-size: 14px;
    margin-bottom: 28px;
  }
  label {
    display: block;
    font-size: 13px;
    color: #555;
    font-weight: 600;
    margin-bottom: 8px;
    text-transform: uppercase;
    letter-spacing: 0.5px;
  }
  input[type="text"] {
    width: 100%;
    padding: 14px 16px;
    font-size: 16px;
    border: 2px solid #e0e0e0;
    border-radius: 12px;
    outline: none;
    transition: border-color 0.2s;
  }
  input[type="text"]:focus {
    border-color: #667eea;
  }
  .btn-main {
    width: 100%;
    padding: 14px;
    margin-top: 16px;
    font-size: 16px;
    font-weight: 600;
    color: #fff;
    background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
    border: none;
    border-radius: 12px;
    cursor: pointer;
    transition: transform 0.1s, box-shadow 0.2s;
  }
  .btn-main:hover { box-shadow: 0 8px 20px rgba(102,126,234,0.4); }
  .btn-main:active { transform: scale(0.98); }
  .result {
    margin-top: 24px;
    padding: 20px;
    background: #f7f8ff;
    border-radius: 12px;
    min-height: 80px;
    display: none;
  }
  .result.show { display: block; animation: fadeIn 0.3s; }
  @keyframes fadeIn { from { opacity: 0; transform: translateY(8px);} to { opacity: 1; transform: translateY(0);} }
  .translation {
    font-size: 28px;
    font-weight: 700;
    color: #764ba2;
    margin-bottom: 8px;
    word-break: break-word;
  }
  .pronunciation {
    font-size: 16px;
    color: #888;
    font-style: italic;
  }
  .reverse-tag {
    display: inline-block;
    margin-top: 10px;
    font-size: 12px;
    font-weight: 600;
    color: #667eea;
    background: #eef0ff;
    border-radius: 8px;
    padding: 4px 10px;
  }
  .correction {
    margin-top: 12px;
    font-size: 13px;
    color: #555;
  }
  .correction b { color: #764ba2; }
  .correction s { color: #aaa; }
  .phrase-token { display: inline-block; margin: 0 8px 8px 0; }
  .phrase-unknown { color: #e53e3e; }
  .phrase-punct { color: #764ba2; }
  .phrase-correction { color: #667eea; }
  .error {
    color: #e53e3e;
    font-weight: 600;
    text-align: center;
  }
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

  function correctionNote(correctedFrom) {
    if (!correctedFrom) return '';
    return `<div class="correction"><s>${escapeHtml(correctedFrom)}</s> → переводим как <b>${escapeHtml(correctedTo)}</b></div>`;
  }
  let correctedTo = '';

  function setCorrectionTo(v) { correctedTo = v || ''; }
  function getCorrectionTo() { return correctedTo; }

  function tokenHtml(p) {
    if (p.punct) {
      return `<div class="phrase-token phrase-punct">${escapeHtml(p.token)}</div>`;
    }
    if (p.found) {
      const rev = p.reverse ? ' <span class="reverse-tag">обратный перевод</span>' : '';
      const fix = p.corrected_from
        ? ` <span class="phrase-correction" title="${escapeHtml(p.corrected_from)}">✎</span>` : '';
      return `<div class="phrase-token">
        <span class="translation">${escapeHtml(p.translation)}</span>${fix}${rev}
        <div class="pronunciation">[${escapeHtml(p.pronunciation)}]</div>
      </div>`;
    }
    return `<div class="phrase-token phrase-unknown">${escapeHtml(p.token)}</div>`;
  }

  function render(data) {
    // Одиночное слово
    if (data.mode === 'single') {
      if (!data.found) {
        return `<p class="error">Слово «${escapeHtml(data.word)}» пока нет в словаре 😔</p>`;
      }
      const rev = data.reverse ? '<span class="reverse-tag">обратный перевод</span>' : '';
      const fix = data.corrected_from
        ? `<div class="correction"><s>${escapeHtml(data.corrected_from)}</s> → переводим как <b>${escapeHtml(data.corrected_to)}</b></div>` : '';
      return `
        <div class="translation">${escapeHtml(data.translation)}</div>
        <div class="pronunciation">[${escapeHtml(data.pronunciation)}]</div>
        ${rev}${fix}`;
    }

    // Фраза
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


# Индекс для обратного перевода: «вэльянское слово -> ключ словаря».
REVERSE_INDEX = {}
for key, entry in DICTIONARY.items():
    t = as_text(entry.get("translation", "")).strip().lower()
    if t:
        REVERSE_INDEX.setdefault(t, key)

ALL_KEYS = list(DICTIONARY.keys())
ALL_TRANSLATIONS = list(REVERSE_INDEX.keys())


def best_match(word):
    """Одно лучшее совпадение по ключам, затем по вэльянским словам."""
    m = get_close_matches(word, ALL_KEYS, n=1, cutoff=FUZZY_CUTOFF)
    if m:
        return m[0], False
    m = get_close_matches(word, ALL_TRANSLATIONS, n=1, cutoff=FUZZY_CUTOFF)
    if m:
        return REVERSE_INDEX[m[0]], True
    return None, False


def single_entry(word):
    """Ищет одно слово: точный ключ -> точный обратный перевод -> автозамена -> None.

    Возвращает dict и флаг exact (было ли совпадение точным)."""
    entry = DICTIONARY.get(word)
    if entry:
        return {"found": True, "reverse": False, "corrected_from": None,
                "translation": as_text(entry["translation"]),
                "pronunciation": entry.get("pronunciation", "")}, True
    if word in REVERSE_INDEX:
        key = REVERSE_INDEX[word]
        entry = DICTIONARY[key]
        return {"found": True, "reverse": True, "corrected_from": None,
                "translation": key,
                "pronunciation": entry.get("pronunciation", "")}, True

    match, was_reverse = best_match(word)
    if match:
        entry = DICTIONARY[match]
        if was_reverse:
            return {"found": True, "reverse": True,
                    "corrected_from": word, "corrected_to": match,
                    "translation": match,
                    "pronunciation": entry.get("pronunciation", "")}, False
        return {"found": True, "reverse": False,
                "corrected_from": word, "corrected_to": match,
                "translation": as_text(entry["translation"]),
                "pronunciation": entry.get("pronunciation", "")}, False
    return None, False


TOKEN_RE = re.compile(r"[\w'’\-]+|[^\w\s]", re.UNICODE)


def is_punct(token):
    return not re.search(r"[\w'’\-]", token, re.UNICODE)


def translate_phrase(word):
    """Разбивает фразу на токены и собирает перевод, исправляя опечатки на лету."""
    tokens = TOKEN_RE.findall(word)
    parts = []
    all_found = True

    for token in tokens:
        if is_punct(token):
            parts.append({"token": token, "found": True, "punct": True,
                          "translation": token, "reverse": False,
                          "corrected_from": None, "pronunciation": ""})
            continue

        found, _ = single_entry(token.lower())
        if found:
            parts.append({"token": token, **found})
        else:
            all_found = False
            parts.append({"token": token, "found": False, "punct": False,
                          "corrected_from": None})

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

    # Фраза — если есть хотя бы один пробел
    if " " in word:
        return jsonify(translate_phrase(word))

    found, _ = single_entry(word)
    if found:
        return jsonify({"mode": "single", **found})

    return jsonify({"found": False, "mode": "single", "word": word})


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)
 
