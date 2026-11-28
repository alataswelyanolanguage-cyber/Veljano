from flask import Flask, render_template_string, request, jsonify
import os
from dictionary import DICTIONARY

app = Flask(__name__)

HTML = """
<!DOCTYPE html>
<html lang="ru">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Мини-переводчик</title>
<script src="https://jsdelivr.net"></script>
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
  }
  .pronunciation-row {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    flex-wrap: wrap;
  }
  .pronunciation {
    font-size: 16px;
    color: #888;
    font-style: italic;
  }
  .btn-speak {
    padding: 8px 14px;
    font-size: 14px;
    font-weight: 600;
    color: #667eea;
    background: #eaeefe;
    border: none;
    border-radius: 8px;
    cursor: pointer;
    transition: background 0.2s, transform 0.1s;
    display: inline-flex;
    align-items: center;
    gap: 6px;
  }
  .btn-speak:hover { background: #dce2fc; }
  .btn-speak:active { transform: scale(0.96); }
  .error {
    color: #e53e3e;
    font-weight: 600;
    text-align: center;
  }
</style>
</head>
<body>
  <div class="card">
    <h1>🔤 Мини-переводчик</h1>
    <p class="subtitle">Русский / English → Вейлский</p>

    <label for="word">Введите слово</label>
    <input type="text" id="word" placeholder="Например: Привет или Hello" autocomplete="off" autofocus>

    <button class="btn-main" onclick="doTranslate()">Перевести</button>

    <div class="result" id="result"></div>
  </div>

<script>
  let currentIPA = '';
  let engineReady = false;

  // Загрузка ядра и базового фонетического профиля eSpeak
  if (typeof meSpeak !== 'undefined') {
    meSpeak.loadConfig("https://jsdelivr.net");
    meSpeak.loadVoice("https://jsdelivr.net", () => {
      engineReady = true;
    });
  }

  // Полная таблица конвертации стандарта МФА (IPA) -> фонемы eSpeak
  const IPA_TO_ESPEAK = [
    // Дифтонги и трифтонги (идут первыми, чтобы не разбиваться на одиночные гласные)
    ['aʊ̯', 'aU'], ['aʊ', 'aU'], ['əʊ̯', '@U'], ['əʊ', '@U'], ['oʊ̯', 'oU'], ['oʊ', 'oU'],
    ['aɪ̯', 'aI'], ['aɪ', 'aI'], ['eɪ̯', 'eI'], ['eɪ', 'eI'], ['ɔɪ̯', 'OI'], ['ɔɪ', 'OI'],
    ['ɪə̯', 'I@'], ['ɪə', 'I@'], ['eə̯', 'e@'], ['eə', 'e@'], ['ʊə̯', 'U@'], ['ʊə', 'U@'],

    // Аффрикаты
    ['tʃ', 'tS'], ['t͡ʃ', 'tS'], ['dʒ', 'dZ'], ['d͡ʒ', 'dZ'],
    ['ts', 'ts'], ['t͡s', 'ts'], ['dz', 'dz'], ['d͡z', 'dz'],
    ['tɕ', 'tS;'], ['dʑ', 'dZ;'], ['pf', 'pf'], ['kx', 'kx'],

    // Согласные: губно-губные и губно-зубные
    ['ɸ', 'p\\'], ['β', 'B'], ['ɱ', 'm'], ['ʋ', 'v\\'], ['ⱱ', 'v'],

    // Согласные: зубные, альвеолярные и постальвеолярные
    ['θ', 'T'], ['ð', 'D'], ['ɾ', 'R'], ['ɽ', 'r.'], ['ɹ', 'r'], ['ɻ', 'r.'],
    ['ɬ', 'K'], ['ɮ', 'K\''], ['ʃ', 'S'], ['ʒ', 'Z'], ['ʂ', 's.'], ['ʐ', 'z.'],
    ['ʈ', 't.'], ['ɖ', 'd.'], ['ɳ', 'n.'], ['ɭ', 'l.'],

    // Согласные: палатальные, велярные, увулярные, фарингальные и глоттальные
    ['c', 'c'], ['ɟ', 'J\\'], ['ç', 'C'], ['ʝ', 'j\\'], ['ɲ', 'n^'], ['ʎ', 'l^'],
    ['ɡ', 'g'], ['ŋ', 'N'], ['x', 'x'], ['ɣ', 'Q'], ['ɰ', 'w'], ['ʟ', 'L'],
    ['q', 'q'], ['ɢ', 'G\\'], ['ɴ', 'N\"'], ['ʀ', 'R\"'], ['χ', 'X'], ['ʁ', 'R'],
    ['ħ', 'H\\'], ['ʕ', '?\\'], ['ʔ', '?'], ['ɦ', 'h\\'], ['ʍ', 'W'],

    // Гласные (все ряды и подъемы таблицы МФА)
    ['i', 'i'], ['y', 'y'], ['ɨ', 'i\"'], ['ʉ', 'u\"'], ['ɯ', 'u-'], ['u', 'u'],
    ['ɪ', 'I'], ['ʏ', 'Y'], ['ʊ', 'U'],
    ['e', 'e'], ['ø', 'Y'], ['ɘ', '@'], ['ɵ', '8'], ['ɤ', 'o-'], ['o', 'o'],
    ['ə', '@'],
    ['ɛ', 'E'], ['œ', 'W'], ['ɜ', '3'], ['ɞ', '3\"'], ['ʌ', 'V'], ['ɔ', 'O'],
    ['æ', '{'], ['ɐ', '6'],
    ['a', 'a'], ['ɶ', '&'], ['ɑ', 'A'], ['ɒ', 'Q'],

    // Ударения, долгота, диакритика и модификаторы
    ['ˈ', '\''], ['ˌ', ','],
    ['ː', ':'], ['ˑ', ':'],
    ['ʲ', ';'], ['ʷ', 'w'], ['ʰ', 'h'], ['ˠ', 'Q'], ['ˤ', '?\\'],
    ['̃', '~'], ['̩', '='], ['̯', ''], ['͡', ''], ['͜', '']
  ];

  function ipaToEspeakPhonemes(ipa) {
    // Берем первый вариант транскрипции, если через / или , указано несколько
    let text = ipa.split('/')[0].split(',')[0];
    text = text.replace(/[\[\]()]/g, '').trim();

    // Последовательно заменяем все символы МФА по полной таблице
    for (const [ipaSymbol, espeakCode] of IPA_TO_ESPEAK) {
      text = text.split(ipaSymbol).join(espeakCode);
    }

    // Двойные квадратные скобки включают в eSpeak режим чистого чтения фонем МФА
    return "[[" + text + "]]";
  }

  function speakIPA() {
    if (!currentIPA) return;

    if (!engineReady || typeof meSpeak === 'undefined') {
      alert('Фонетический движок загружается, попробуйте через пару секунд');
      return;
    }

    const phonemeString = ipaToEspeakPhonemes(currentIPA);
    meSpeak.speak(phonemeString, {
      speed: 135,
      pitch: 45
    });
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

      if (data.found) {
        currentIPA = data.pronunciation;
        result.innerHTML = `
          <div class="translation">${data.translation}</div>
          <div class="pronunciation-row">
            <div class="pronunciation">[${data.pronunciation}]</div>
            <button type="button" class="btn-speak" onclick="speakIPA()">🔊 Озвучить МФА</button>
          </div>
        `;
      } else {
        currentIPA = '';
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
 
