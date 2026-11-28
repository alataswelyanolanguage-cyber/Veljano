from flask import Flask, render_template_string, request, jsonify
from difflib import get_close_matches
import re
import os
from dictionary import DICTIONARY

app = Flask(__name__)

FUZZY_CUTOFF = 0.75   # порог похожести: 1.0 — точное совпадение, меньше — свободнее
MAX_SUGGESTIONS = 3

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
  .phrase-token { display: inline-block; margin: 0 8px 8px 0; }
  .phrase-unknown { color: #e53e3e; }
  .phrase-punct { color: #764ba2; }
  .suggestion {
    margin-top: 14px;
    font-size: 14px;
    color: #555;
  }
  .suggestion b { color: #764ba2; }
  .suggestion a {
    color: #667eea;
    cursor: pointer;
    text-decoration: underline;
  }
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

  function tokenHtml(p) {
    if (p.found) {
      const rev = p.reverse ? ' <span class="reverse-tag">обратный перевод</span>' : '';
      return `<div class="phrase-token">
        <span class="translation">${escapeHtml(p.translation)}</span>${rev}
        <div class="pronunciation">[${escapeHtml(p.pronunciation)}]</div>
      </div>`;
    }
    return `<div class="phrase-token phrase-unknown">${escapeHtml(p.token)}</div>`;
  }

  function render(data) {
    // Одиночное слово — точное совпадение
    if (data.mode === 'single' && data.found) {
      const rev = data.reverse ? '<span class="reverse-tag">обратный перевод</span>' : '';
      return `
        <div class="translation">${escapeHtml(data.translation)}</div>
        <div class="pronunciation">[${escapeHtml(data.pronunciation)}]</div>
        ${rev}`;
    }

    // Фраза
    if (data.mode === 'phrase') {
      let html = data.parts.map(tokenHtml).join('');
      if (data.found) return html;

      const sugg = Object.entries(data.suggestions || {})
        .map(([token, list]) => {
          const links = list.map(s =>
            `<a onclick="applySuggestion('${escapeHtml(s).replace(/'/g, "\\'")}')">${escapeHtml(s)}</a>`
          ).join(', ');
          return `«${escapeHtml(token)}» — может быть: ${links}?`;
        })
        .join('<br>');

      return html + `<div class="suggestion">Не знаю слов:<br>${sugg}</div>`;
    }

    // Одиночное слово — ничего не нашлось
    let html = `<p class="error">Слово «${escapeHtml(data.word)}» пока нет в словаре 😔</p>`;
    if (data.suggestions && data.suggestions.length) {
      const links = data.suggestions.map(s =>
        `<a onclick="applySuggestion('${escapeHtml(s).replace(/'/g, "\\'")}')">${escapeHtml(s)}</a>`
      ).join(', ');
      html += `<div class="suggestion">Может быть, вы имели в виду: <b>${links}</b>?</div>`;
    }
    return html;
  }

  function applySuggestion(word) {
    const input = document.getElementById('word');
    input.value = word;
    doTranslate();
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
# Собирается один раз при старте, а не на каждый запрос.
REVERSE_INDEX = {}
for key, entry in DICTIONARY.items():
    t = as_text(entry.get("translation", "")).strip().lower()
    if t:
        REVERSE_INDEX.setdefault(t, key)

ALL_KEYS = list(DICTIONARY.keys())
ALL_TRANSLATIONS = list(REVERSE_INDEX.keys())


def fuzzy_source(word):
    """Похожие ключи словаря (русский/английский/китайский)."""
    return get_close_matches(word, ALL_KEYS, n=MAX_SUGGESTIONS, cutoff=FUZZY_CUTOFF)


def fuzzy_reverse(word):
    """Похожие вэльянские переводы — если ввод похож на вэльянское слово."""
    return get_close_matches(word, ALL_TRANSLATIONS, n=MAX_SUGGESTIONS, cutoff=FUZZY_CUTOFF)


def single_entry(word):
    """Ищет одно слово: точный ключ -> точный обратный перевод -> None."""
    entry = DICTIONARY.get(word)
    if entry:
        return {"found": True, "reverse": False,
                "translation": as_text(entry["translation"]),
                "pronunciation": entry.get("pronunciation", "")}
    if word in REVERSE_INDEX:
        key = REVERSE_INDEX[word]
        entry = DICTIONARY[key]
        return {"found": True, "reverse": True,
                "translation": key,
                "pronunciation": entry.get("pronunciation", "")}
    return None


TOKEN_RE = re.compile(r"[\w'’\-]+|[^\w\s]", re.UNICODE)


def is_punct(token):
    return not re.search(r"[\w'’\-]", token, re.UNICODE)


def translate_phrase(word):
    """Разбивает фразу на токены и собирает перевод."""
    tokens = TOKEN_RE.findall(word)
    parts, suggestions, all_found = [], {}, True

    for token in tokens:
        if is_punct(token):
            # пунктуацию переносим как есть, помечая, чтобы не съела красным
            parts.append({"token": token, "found": True, "punct": True,
                          "translation": token, "reverse": False,
                          "pronunciation": ""})
            continue

        found = single_entry(token.lower())
        if found:
            parts.append({"token": token, **found})
        else:
            all_found = False
            parts.append({"token": token, "found": False})
            # нечёткие подсказки: и по исходникам, и по вэльянским словам
            sugg = fuzzy_source(token.lower()) or \
                   [REVERSE_INDEX[t] for t in fuzzy_reverse(token.lower())]
            if sugg:
                suggestions[token] = list(dict.fromkeys(sugg))[:MAX_SUGGESTIONS]

    return {"found": all_found, "mode": "phrase",
            "parts": parts, "suggestions": suggestions}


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

    found = single_entry(word)
    if found:
        return jsonify({"mode": "single", **found})

    suggestions = fuzzy_source(word)
    if not suggestions:
        suggestions = [REVERSE_INDEX[t] for t in fuzzy_reverse(word)]

    return jsonify({"found": False, "mode": "single",
                    "word": word, "suggestions": suggestions})


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)
         
