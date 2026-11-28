from flask import Flask, render_template_string, request, jsonify
import os

app = Flask(__name__)

# Словарь перевода
DICTIONARY = {
    "привет": {"translation": "vejl", "pronunciation": "vəjl"},
    "пока": {"translation": "ajo", "pronunciation": "ˈaˌjo"},
    "спасибо": {"translation": "djanke", "pronunciation": "ˈdjanˌke"},
    
}

HTML = """
<!DOCTYPE html>
<html lang="ru">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Мини-переводчик</title>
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
  button {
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
  button:hover { box-shadow: 0 8px 20px rgba(102,126,234,0.4); }
  button:active { transform: scale(0.98); }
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
    margin-bottom: 6px;
  }
  .pronunciation {
    font-size: 16px;
    color: #888;
    font-style: italic;
  }
  .error {
    color: #e53e3e;
    font-weight: 600;
    text-align: center;
  }
  .hint {
    margin-top: 20px;
    font-size: 12px;
    color: #aaa;
    text-align: center;
  }
  .hint code {
    background: #f0f0f0;
    padding: 2px 6px;
    border-radius: 4px;
    color: #666;
  }
</style>
</head>
<body>
  <div class="card">
    <h1>🔤 Мини-переводчик</h1>
    <p class="subtitle">Русский → Вейлский (демо)</p>

    <label for="word">Введите слово</label>
    <input type="text" id="word" placeholder="Например: Привет" autocomplete="off" autofocus>

    <button onclick="doTranslate()">Перевести</button>

    <div class="result" id="result"></div>

    <p class="hint">Доступно: <code>привет</code>, <code>пока</code></p>
  </div>

<script>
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

      if (data.found) {
        result.innerHTML = `
          <div class="translation">${data.translation}</div>
          <div class="pronunciation">[${data.pronunciation}]</div>
        `;
      } else {
        result.innerHTML = `<p class="error">Слово «${word}» пока нет в словаре 😔</p>`;
      }
    } catch (e) {
      result.className = 'result show';
      result.innerHTML = '<p class="error">Ошибка соединения</p>';
    }
  }

  document.getElementById('word').addEventListener('keypress', (e) => {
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
    word = (data.get("word") or "").strip().lower()

    entry = DICTIONARY.get(word)
    if entry:
        return jsonify({
            "found": True,
            "translation": entry["translation"],
            "pronunciation": entry["pronunciation"]
        })
    return jsonify({"found": False})

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)
    
