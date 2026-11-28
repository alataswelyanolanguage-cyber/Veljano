from flask import Flask, render_template_string, request, jsonify
import os
import re
import unicodedata

try:
    import deepl
    DEEPL_AVAILABLE = True
except ImportError:
    DEEPL_AVAILABLE = False

from dictionary import DICTIONARY

app = Flask(__name__)

DEEPL_KEY = os.environ.get("DEEPL_KEY", "").strip()
DEEPL_FREE = os.environ.get("DEEPL_FREE", "1") == "1"

_translator = None
if DEEPL_AVAILABLE and DEEPL_KEY:
    try:
        if DEEPL_FREE:
            _translator = deepl.Translator(DEEPL_KEY, server_url="https://api-free.deepl.com")
        else:
            _translator = deepl.Translator(DEEPL_KEY)
    except Exception as e:
        print(f"[DeepL] init failed: {e}")
        _translator = None


def normalize_word(word: str) -> str:
    return unicodedata.normalize("NFC", word.strip().lower())


def strip_diacritics(word: str) -> str:
    decomposed = unicodedata.normalize("NFKD", word)
    return "".join(c for c in decomposed if not unicodedata.combining(c))


def lookup_veljano(russian_word: str):
    key = normalize_word(russian_word)
    entry = DICTIONARY.get(key)
    if entry:
        return entry
    return DICTIONARY.get(strip_diacritics(key))


def is_russian(text: str) -> bool:
    """Кириллица (кроме укр. і/ї/є/ґ) составляет ≥ 50% букв."""
    letters = [c for c in text if c.isalpha()]
    if not letters:
        return False
    ukr_only = set("іїєґІЇЄҐ")
    cyrillic = sum(1 for c in letters if "\u0400" <= c <= "\u04FF")
    ukr = sum(1 for c in letters if c in ukr_only)
    return cyrillic / len(letters) >= 0.5 and ukr == 0


def is_english(text: str) -> bool:
    """Латиница (без диакритики других языков) составляет ≥ 50% букв,
    и в тексте нет не-ASCII букв (é, ü, ñ, ß, ł, ą…)."""
    letters = [c for c in text if c.isalpha()]
    if not letters:
        return False
    # если есть буквы вне ASCII — это скорее не английский
    if any(ord(c) > 127 for c in letters):
        return False
    latin = sum(1 for c in letters if "a" <= c.lower() <= "z")
    return latin / len(letters) >= 0.5


def translate_to_russian(text: str):
    if _translator is None:
        return None, None
    try:
        result = _translator.translate_text(text, target_lang="RU")
        return result.text, result.detected_source_lang
    except Exception as e:
        print(f"[DeepL] translate error: {e}")
        return None, None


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
    max-width: 560px;
    box-shadow: 0 20px 60px rgba(0,0,0,0.3);
  }
  h1 { font-size: 24px; color: #333; margin-bottom: 8px; text-align: center; }
  .subtitle {
    text-align: center; color: #888; font-size: 13px;
    margin-bottom: 24px; line-height: 1.5;
  }
  label {
    display: block; font-size: 13px; color: #555; font-weight: 600;
    margin-bottom: 8px; text-transform: uppercase; letter-spacing: 0.5px;
  }
  textarea {
    width: 100%; padding: 14px 16px; font-size: 16px;
    border: 2px solid #e0e0e0; border-radius: 12px; outline: none;
    transition: border-color 0.2s; resize: vertical; min-height: 90px;
    font-family: inherit;
  }
  textarea:focus { border-color: #667eea; }
  .btn-main {
    width: 100%; padding: 14px; margin-top: 16px;
    font-size: 16px; font-weight: 600; color: #fff;
    background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
    border: none; border-radius: 12px; cursor: pointer;
    transition: transform 0.1s, box-shadow 0.2s;
  }
  .btn-main:hover { box-shadow: 0 8px 20px rgba(102,126,234,0.4); }
  .btn-main:active { transform: scale(0.98); }
  .btn-main:disabled { opacity: 0.6; cursor: wait; }
  .result {
    margin-top: 24px; padding: 20px; background: #f7f8ff;
    border-radius: 12px; min-height: 80px; display: none;
  }
  .result.show { display: block; animation: fadeIn 0.3s; }
  @keyframes fadeIn {
    from { opacity: 0; transform: translateY(8px); }
    to { opacity: 1; transform: translateY(0); }
  }
  .step {
    font-size: 11px; color: #999; text-transform: uppercase;
    letter-spacing: 0.5px; margin-bottom: 4px;
  }
  .russian {
    font-size: 18px; color: #444; margin-bottom: 16px;
    padding-bottom: 12px; border-bottom: 1px dashed #ddd;
  }
  .russian .lang-tag {
    display: inline-block; font-size: 11px; background: #eaeefe;
    color: #667eea; padding: 2px 8px; border-radius: 6px;
    margin-left: 8px; vertical-align: middle; font-weight: 600;
  }
  .translation {
    font-size: 26px; font-weight: 700; color: #764ba2;
    margin-bottom: 8px; word-break: break-word;
  }
  .pronunciation { font-size: 16px; color: #888; font-style: italic; }
  .error { color: #e53e3e; font-weight: 600; text-align: center; }
  .error small { display: block; color: #999; font-weight: 400; margin-top: 6px; font-size: 12px; }
</style>
</head>
<body>
  <div class="card">
    <h1>🔤 Переводчик Veljano</h1>
    <p class="subtitle">
      Русский и английский ищутся напрямую.<br>
      Любой другой язык → DeepL → русский → Вэльянский.
    </p>

    <label for="word">Текст</label>
    <textarea id="word" placeholder="Привет · Hello · Hallo · 你好 · こんにちは · مرحبا · Merhaba…" autofocus></textarea>

    <button type="button" class="btn-main" id="btn" onclick="doTranslate()">Перевести</button>

    <div class="result" id="result"></div>
  </div>

<script>
  function escapeHtml(s) {
    return String(s).replace(/[&<>"']/g, c =>
      ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  }

  async function doTranslate() {
    const input = document.getElementById('word');
    const result = document.getElementById('result');
    const btn = document.getElementById('btn');
    const text = input.value.trim();

    if (!text) {
      result.className = 'result show';
      result.innerHTML = '<p class="error">Введите текст</p>';
      return;
    }

    btn.disabled = true;
    btn.textContent = 'Переводим…';
    result.className = 'result';

    try {
      const res = await fetch('/api/translate', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({text: text})
      });
      const data = await res.json();
      result.className = 'result show';

      if (data.error) {
        result.innerHTML = `<p class="error">${escapeHtml(data.error)}
          <small>${escapeHtml(data.hint || '')}</small></p>`;
        return;
      }

      if (data.found) {
        const langTag = data.source_lang
          ? `<span class="lang-tag">${escapeHtml(data.source_lang)}</span>` : '';
        const ruBlock = (data.russian && data.translated)
          ? `<div class="step">На русском</div>
             <div class="russian">${escapeHtml(data.russian)}${langTag}</div>`
          : '';
        result.innerHTML = `
          ${ruBlock}
          <div class="step">На Вэльянском</div>
          <div class="translation">${escapeHtml(data.translation)}</div>
          <div class="pronunciation">[${escapeHtml(data.pronunciation)}]</div>
        `;
      } else {
        result.innerHTML = `
          <p class="error">Вэльянского перевода пока нет 😔
            <small>Слово «${escapeHtml(data.russian || text)}» не найдено в словаре.</small>
          </p>`;
      }
    } catch (e) {
      result.className = 'result show';
      result.innerHTML = `<p class="error">Ошибка соединения
        <small>${escapeHtml(String(e))}</small></p>`;
    } finally {
      btn.disabled = false;
      btn.textContent = 'Перевести';
    }
  }

  document.getElementById('word').addEventListener('keydown', function(e) {
    if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) doTranslate();
  });
</script>
</body>
</html>
"""


@app.route("/")
def index():
    return render_template_string(HTML)


@app.route("/api/translate", methods=["POST"])
def translate():
    data = request.get_json(silent=True) or {}
    text = (data.get("text") or "").strip()
    if not text:
        return jsonify({"found": False, "error": "Пустой запрос"})

    if len(text) > 5000:
        return jsonify({
            "found": False,
            "error": "Слишком длинный текст",
            "hint": "Максимум 5000 символов"
        })

    # 1) Прямой поиск (русский + английский + 15 языков)
    direct = lookup_veljano(text)
    if direct:
        return jsonify({
            "found": True,
            "russian": text,
            "translated": False,
            "source_lang": None,
            "translation": direct["translation"],
            "pronunciation": direct["pronunciation"]
        })

    # 2) Русский или английский — DeepL НЕ вызываем
    if is_russian(text) or is_english(text):
        return jsonify({
            "found": False,
            "russian": text,
            "source_lang": "RU" if is_russian(text) else "EN",
            "error": None
        })

    # 3) Иностранный язык → DeepL → русский
    if _translator is None:
        return jsonify({
            "found": False,
            "russian": text,
            "error": "DeepL API не настроен",
            "hint": "Задайте переменную окружения DEEPL_KEY (deepl.com/pro-api)."
        })

    russian, src_lang = translate_to_russian(text)
    if russian is None:
        return jsonify({
            "found": False,
            "russian": None,
            "error": "Не удалось получить перевод от DeepL",
            "hint": "Проверьте ключ DEEPL_KEY и лимит символов."
        })

    # 4) Русский → Вэльянский
    entry = lookup_veljano(russian)
    if not entry:
        cleaned = russian.strip(" .,!?;:«»\"'()").lower()
        entry = lookup_veljano(cleaned)
        if not entry:
            return jsonify({
                "found": False,
                "russian": russian,
                "source_lang": src_lang,
                "error": None
            })

    return jsonify({
        "found": True,
        "russian": russian,
        "translated": True,
        "source_lang": src_lang,
        "translation": entry["translation"],
        "pronunciation": entry["pronunciation"]
    })


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)
