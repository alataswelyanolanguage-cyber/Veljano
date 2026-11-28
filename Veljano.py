from flask import Flask, render_template_string, request, jsonify
import os
import re
import deepl
from dictionary import DICTIONARY

app = Flask(__name__)

# Подключение DeepL
DEEPL_KEY = os.environ.get("DEEPL_KEY", "").strip()
translator = deepl.Translator(DEEPL_KEY, server_url="https://api-free.deepl.com") if DEEPL_KEY else None

def is_ru_or_en(text):
    """Проверяет, является ли текст русским или английским."""
    # Если есть кириллица — это русский (или похожий)
    if re.search(r'[а-яА-ЯёЁ]', text):
        return True
    # Если есть латиница (и нет других алфавитов) — это английский
    if re.search(r'[a-zA-Z]', text) and not re.search(r'[^\x00-\x7F]', text):
        return True
    return False

HTML = r"""
<!DOCTYPE html>
<html lang="ru">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Переводчик Veljano</title>
<style>
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); min-height: 100vh; display: flex; align-items: center; justify-content: center; padding: 20px; }
  .card { background: #fff; border-radius: 20px; padding: 40px; width: 100%; max-width: 480px; box-shadow: 0 20px 60px rgba(0,0,0,0.3); }
  h1 { font-size: 24px; color: #333; margin-bottom: 8px; text-align: center; }
  .subtitle { text-align: center; color: #888; font-size: 14px; margin-bottom: 28px; }
  label { display: block; font-size: 13px; color: #555; font-weight: 600; margin-bottom: 8px; text-transform: uppercase; letter-spacing: 0.5px; }
  input[type="text"] { width: 100%; padding: 14px 16px; font-size: 16px; border: 2px solid #e0e0e0; border-radius: 12px; outline: none; transition: border-color 0.2s; }
  input[type="text"]:focus { border-color: #667eea; }
  .btn-main { width: 100%; padding: 14px; margin-top: 16px; font-size: 16px; font-weight: 600; color: #fff; background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); border: none; border-radius: 12px; cursor: pointer; transition: transform 0.1s, box-shadow 0.2s; }
  .btn-main:hover { box-shadow: 0 8px 20px rgba(102,126,234,0.4); }
  .btn-main:active { transform: scale(0.98); }
  .btn-main:disabled { opacity: 0.7; cursor: wait; }
  .result { margin-top: 24px; padding: 20px; background: #f7f8ff; border-radius: 12px; min-height: 80px; display: none; }
  .result.show { display: block; animation: fadeIn 0.3s; }
  @keyframes fadeIn { from { opacity: 0; transform: translateY(8px);} to { opacity: 1; transform: translateY(0);} }
  .translation { font-size: 28px; font-weight: 700; color: #764ba2; margin-bottom: 8px; }
  .pronunciation { font-size: 16px; color: #888; font-style: italic; }
  .error { color: #e53e3e; font-weight: 600; text-align: center; }
</style>
</head>
<body>
  <div class="card">
    <h1>🔤 Переводчик Veljano</h1>
    <p class="subtitle">Русский / English / Другие → Вэльянский</p>

    <label for="word">Введите слово</label>
    <input type="text" id="word" placeholder="Например: Привет, Hello, 你好..." autocomplete="off" autofocus>

    <button type="button" class="btn-main" id="btn" onclick="doTranslate()">Перевести</button>

    <div class="result" id="result"></div>
  </div>

<script>
  function escapeHtml(s) {
    return String(s).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  }

  async function doTranslate() {
    const input = document.getElementById('word');
    const result = document.getElementById('result');
    const btn = document.getElementById('btn');
    const word = input.value.trim();

    if (!word) return;

    btn.disabled = true; btn.textContent = 'Ищем...';
    result.className = 'result';

    try {
      const res = await fetch('/api/translate', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({word: word})
      });
      const data = await res.json();
      result.className = 'result show';

      if (data.found) {
        result.innerHTML = `
          <div class="translation">${escapeHtml(data.translation)}</div>
          <div class="pronunciation">[${escapeHtml(data.pronunciation)}]</div>
        `;
      } else {
        result.innerHTML = `<p class="error">Слово «${escapeHtml(word)}» пока нет в словаре 😔</p>`;
      }
    } catch (e) {
      result.className = 'result show';
      result.innerHTML = '<p class="error">Ошибка соединения</p>';
    } finally {
      btn.disabled = false; btn.textContent = 'Перевести';
    }
  }

  document.getElementById('word').addEventListener('keypress', function(e) {
    if (e.key === 'Enter') doTranslate();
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
    word = (data.get("word") or "").strip()
    
    if not word:
        return jsonify({"found": False})
        
    word_lower = word.lower()

    # 1. Прямой поиск в словаре (для русского и английского)
    if word_lower in DICTIONARY:
        entry = DICTIONARY[word_lower]
        return jsonify({
            "found": True,
            "translation": entry["translation"],
            "pronunciation": entry["pronunciation"]
        })

    # 2. Если это НЕ русский и НЕ английский — переводим через DeepL
    if not is_ru_or_en(word):
        if translator:
            try:
                # Переводим на русский
                russian = translator.translate_text(word, target_lang="RU").text.lower()
                # Чистим от возможных точек в конце
                russian = russian.strip(" .,!?;:«»\"'()")
                
                # Ищем русский перевод в словаре
                if russian in DICTIONARY:
                    entry = DICTIONARY[russian]
                    return jsonify({
                        "found": True,
                        "translation": entry["translation"],
                        "pronunciation": entry["pronunciation"]
                    })
            except Exception as e:
                print(f"Ошибка DeepL: {e}")

    # Если ничего не нашли
    return jsonify({"found": False})

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)
