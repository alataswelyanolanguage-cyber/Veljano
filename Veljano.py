from flask import Flask, render_template_string, request, jsonify
from collections import Counter, defaultdict
import urllib.request
import re
import os

app = Flask(__name__)

CORPUS_URLS = [
    "https://raw.githubusercontent.com/alataswelyanolanguage-cyber/Veljano/master/Textvel.txt",
]
GRAMMAR_URLS = [
    "https://raw.githubusercontent.com/alataswelyanolanguage-cyber/Veljano/master/Velgrammar",
]

HTML = r"""
<!DOCTYPE html>
<html lang="ru">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Нейро-переводчик Veljano AI (v9.5 RU/EN)</title>
<style>
  * { box-sizing: border-box; }
  body { font-family: -apple-system, BlinkMacSystemFont, sans-serif; min-height: 100vh; display: flex; justify-content: center; padding: 20px; margin: 0; transition: background .3s; }
  body.theme-orange { background: linear-gradient(135deg, #f6a723, #e8821e); }
  body.theme-purple { background: linear-gradient(135deg, #667eea, #764ba2); }
  .wrap { width: 100%; max-width: 600px; }
  .card { background: #fff; padding: 28px; border-radius: 18px; box-shadow: 0 10px 30px rgba(0,0,0,0.2); }
  .head { display: flex; align-items: center; justify-content: space-between; gap: 10px; margin-bottom: 15px; }
  h2 { margin: 0; color: #333; font-size: 20px; }
  .profile-btn { width: 42px; height: 42px; min-width: 42px; padding: 0; margin: 0; border-radius: 50%; background: linear-gradient(135deg, #f6a723, #e8821e); display: flex; align-items: center; justify-content: center; cursor: pointer; }
  body.theme-purple .profile-btn { background: linear-gradient(135deg, #667eea, #764ba2); }
  .profile-btn svg { width: 22px; height: 22px; fill: #fff; }
  input[type=text] { width: 100%; padding: 14px; margin-bottom: 15px; border: 2px solid #e0e0e0; border-radius: 10px; font-size: 16px; outline: none; transition: border-color .15s; }
  input[type=text]:focus { border-color: #f6a723; }
  body.theme-purple input[type=text]:focus { border-color: #667eea; }
  button.tr { width: 100%; padding: 14px; background: linear-gradient(135deg, #f6a723, #e8821e); color: #fff; border: none; border-radius: 10px; cursor: pointer; font-size: 16px; font-weight: bold; margin-bottom: 10px; transition: opacity .15s; }
  body.theme-purple button.tr { background: linear-gradient(135deg, #667eea, #764ba2); }
  button.tr:hover { opacity: 0.9; }
  .result { margin-top: 15px; padding: 15px; background: #f7f8ff; border-radius: 10px; display: none; line-height: 1.5; }
  .result.show { display: block; }
  .word { font-size: 22px; font-weight: bold; color: #e8821e; white-space: pre-wrap; margin-bottom: 5px; }
  body.theme-purple .word { color: #764ba2; }
  .fixed-badge { display: inline-block; font-size: 12px; font-weight: bold; color: #059669; background: #ecfdf5; border-left: 4px solid #10b981; padding: 6px 10px; border-radius: 4px; margin-top: 8px; }
  .warning { color: #d97706; font-size: 13px; font-weight: bold; margin-top: 8px; padding: 8px; background: #fffbeb; border-left: 4px solid #d97706; border-radius: 4px;}
  .source { font-size: 12px; color: #888; margin-top: 5px; font-style: italic; }
  .copy { margin-top: 10px; width: auto; padding: 8px 16px; font-size: 13px; background: #e8821e; }
  body.theme-purple .copy { background: #764ba2; }
  .history { margin-top: 20px; border-top: 1px solid #eee; padding-top: 12px; display: none; }
  .history.show { display: block; }
  .history h4 { margin: 0 0 8px; font-size: 13px; color: #666; }
  .hitem { font-size: 13px; padding: 6px 0; color: #444; border-bottom: 1px dashed #eee; cursor: pointer; }
  .hitem:hover { color: #e8821e; }
  body.theme-purple .hitem:hover { color: #764ba2; }
  .hitem b { color: #e8821e; }
  body.theme-purple .hitem b { color: #764ba2; }
  .overlay { display: none; position: fixed; inset: 0; background: rgba(0,0,0,.45); z-index: 10; align-items: center; justify-content: center; padding: 20px; }
  .overlay.show { display: flex; }
  .modal { background: #fff; border-radius: 16px; padding: 24px; width: 100%; max-width: 380px; box-shadow: 0 10px 40px rgba(0,0,0,.3); }
  .modal h3 { margin: 0 0 14px; color: #333; }
  .msection { font-size: 13px; font-weight: bold; color: #888; margin: 14px 0 8px; }
  .gopt { display: flex; align-items: center; gap: 10px; padding: 12px; border: 2px solid #e0e0e0; border-radius: 10px; margin-bottom: 10px; cursor: pointer; transition: border-color .15s; }
  .gopt:hover { border-color: #f0c07a; }
  .gopt.sel { border-color: #e8821e; background: #fff8ee; }
  .gopt input { margin: 0; }
  .topt { display: inline-block; padding: 10px 16px; border: 2px solid #e0e0e0; border-radius: 10px; margin: 0 8px 8px 0; cursor: pointer; font-size: 14px; transition: border-color .15s; }
  .topt.sel { border-color: #e8821e; background: #fff8ee; font-weight: bold; }
  .modal .save { width: 100%; padding: 12px; background: linear-gradient(135deg, #f6a723, #e8821e); color: #fff; border: none; border-radius: 10px; font-size: 15px; font-weight: bold; cursor: pointer; margin-top: 8px; }
  .modal .close { margin-top: 8px; width: 100%; padding: 10px; background: #f0f0f0; color: #555; border: none; border-radius: 10px; font-size: 14px; cursor: pointer; }
</style>
</head>
<body class="theme-orange">
<div class="wrap">
  <div class="card">
    <div class="head">
      <h2>Переводчик v9.5 (RU/EN → Veljano)</h2>
      <button class="profile-btn" onclick="openProfile()" title="Профиль">
        <svg viewBox="0 0 24 24"><path d="M12 12c2.7 0 4.8-2.1 4.8-4.8S14.7 2.4 12 2.4 7.2 4.5 7.2 7.2 9.3 12 12 12zm0 2.4c-3.2 0-9.6 1.6-9.6 4.8v2.4h19.2v-2.4c0-3.2-6.4-4.8-9.6-4.8z"/></svg>
      </button>
    </div>
    <input type="text" id="word" placeholder="Введите текст (рус / англ)..." onkeypress="if(event.key==='Enter') doTranslate()">
    <button class="tr" onclick="doTranslate()">Перевести</button>
    <div class="result" id="result"></div>
    <div class="history" id="history"><h4>Последние переводы</h4><div id="hlist"></div></div>
  </div>
</div>

<div class="overlay" id="overlay">
  <div class="modal">
    <h3>Профиль</h3>
    <div class="msection">Пол</div>
    <label class="gopt" onclick="pickGender('male', this)"><input type="radio" name="gender" value="male"> Мужской</label>
    <label class="gopt" onclick="pickGender('female', this)"><input type="radio" name="gender" value="female"> Женский</label>
    <label class="gopt" onclick="pickGender('none', this)"><input type="radio" name="gender" value="none"> Не указывать</label>
    <div class="msection">Фон</div>
    <span class="topt" onclick="pickTheme('orange', this)">🟠 Оранжевый</span>
    <span class="topt" onclick="pickTheme('purple', this)">🟣 Фиолетовый</span>
    <button class="save" onclick="saveProfile()">Сохранить</button>
    <button class="close" onclick="closeProfile()">Закрыть</button>
  </div>
</div>

<script>
  let gender = localStorage.getItem('veljano_gender') || 'none';
  let theme = localStorage.getItem('veljano_theme') || 'orange';
  const history = [];

  function applyTheme(t) {
    document.body.className = 'theme-' + t;
    document.querySelectorAll('.topt').forEach(el => el.classList.toggle('sel', el.textContent.includes('Оранжевый') ? t === 'orange' : t === 'purple'));
  }
  applyTheme(theme);

  function openProfile() {
    document.getElementById('overlay').classList.add('show');
    document.querySelectorAll('input[name=gender]').forEach(r => r.checked = r.value === gender);
    document.querySelectorAll('.gopt').forEach(l => l.classList.toggle('sel', l.querySelector('input').value === gender));
    document.querySelectorAll('.topt').forEach(el => el.classList.toggle('sel', el.textContent.includes('Оранжевый') ? theme === 'orange' : theme === 'purple'));
  }
  function closeProfile() { document.getElementById('overlay').classList.remove('show'); }
  function pickGender(val, el) { el.querySelector('input').checked = true; }
  function pickTheme(val, el) { theme = val; applyTheme(val); }
  function saveProfile() {
    gender = document.querySelector('input[name=gender]:checked').value;
    localStorage.setItem('veljano_gender', gender);
    localStorage.setItem('veljano_theme', theme);
    closeProfile();
  }

  async function doTranslate() {
    const w = document.getElementById('word').value;
    if(!w.trim()) return;
    const res = document.getElementById('result');
    res.className = 'result show';
    res.innerHTML = 'Глубокий анализ...';

    try {
      const r = await fetch('/api/translate', {
        method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({word: w, gender: gender})
      });
      const d = await r.json();
      let html = `<div class="word">${d.translation}</div>`;
      if (d.corrected) html += `<div class="fixed-badge">✓ Исправлено: ${d.corrected}</div>`;
      if (d.gender_applied) html += `<div class="fixed-badge">👤 Форма по полу: ${d.gender_applied}</div>`;
      if (d.warning) html += `<div class="warning">⚠️ ${d.warning}</div>`;
      html += `<div class="source">Источник: ${d.source}</div>`;
      html += `<button class="copy" onclick="copyResult(this)">Копировать</button>`;
      res.innerHTML = html;
      addHistory(w.trim(), d.translation);
    } catch (err) {
      res.innerHTML = `<div style="color:red;">Сбой: ${err.message}</div>`;
    }
  }

  function copyResult(btn) {
    const text = btn.parentElement.querySelector('.word').textContent;
    navigator.clipboard.writeText(text);
    btn.textContent = 'Скопировано ✓';
    setTimeout(() => { btn.textContent = 'Копировать'; }, 1500);
  }

  function addHistory(q, t) {
    history.unshift({q, t});
    if (history.length > 5) history.pop();
    const box = document.getElementById('history');
    box.className = 'history show';
    document.getElementById('hlist').innerHTML = history.map(
      h => `<div class="hitem" onclick="setEx('${h.q.replace(/'/g, "\\'")}')">${h.q} → <b>${h.t}</b></div>`
    ).join('');
  }
</script>
</body>
</html>
"""

# ═══════════════════════════════════════════════════════════════════
# БАЗА ЗНАНИЙ
# ═══════════════════════════════════════════════════════════════════
PHRASE_DICT = {}                          # RU -> VEL (фраза и отдельные слова)
STRICT_DICT = {}                          # RU -> VEL (строгое слово в слово)
EN_PHRASE_DICT = {}                       # EN -> VEL
EN_STRICT_DICT = {}                       # EN -> VEL
PHRASE_WORD_DICT = {}                     # слова, извлечённые из фраз («бел снег» -> «бел», «снег»)
LINE_BLOCKS = []                          # [{ru:[], en:[], vel:[]}]
GENERATED_NGRAMS = defaultdict(Counter)   # RU n-граммы -> VEL
EN_NGRAMS = defaultdict(Counter)          # EN n-граммы -> VEL

KNOWN_WORDS = {"ru": set(), "en": set()}
STEM_INDEX = {}                           # корень -> перевод

# ═══════════════════════════════════════════════════════════════════
# ГРАММАТИКА: ГЛАГОЛЫ (значения по умолчанию; Velgrammar их перезаписывает)
# ═══════════════════════════════════════════════════════════════════
GRAMMAR_CONJ = {                          # лицо -> (окончания, буква Veljano)
    "1": (("ю", "у", "ем", "им"), "ï"),
    "2": (("ешь", "ишь", "ете", "ите"), "u"),
    "3": (("ет", "ит", "ут", "ют", "ат", "ят"), "e"),
}
GRAMMAR_INF_SUFFIXES = ["ть", "ти", "чь", "т"]
GRAMMAR_RULES = {}                        # простые замены целых слов
GRAMMAR_PLURAL_NOSUBJ = "z"               # мн.ч. без подлежащего: +z
GRAMMAR_PAST = {("sg", "imp"): "n", ("sg", "perf"): "ns",
                ("pl", "imp"): "nz", ("pl", "perf"): "nsyz"}
GRAMMAR_FUT = {("sg", "imp"): "jü", ("sg", "perf"): "j",
               ("pl", "imp"): "jüz", ("pl", "perf"): "jz"}
GRAMMAR_PAST_NROOT = "m"                  # корень на -n: kjanwï -> kjamwï
GRAMMAR_NEG = "ajn"                       # отрицание слитно
GRAMMAR_COPULA = {"1": "wïllwï", "2": "wïllwu", "3": "wïllwe"}        # состояние
GRAMMAR_COPULA_LOC = {"1": "'nwï", "2": "'nwu", "3": "nwe"}           # место
GRAMMAR_NEG_EXIST = "najn"                # «нет» (место/момент)

# ═══════════════════════════════════════════════════════════════════
# ГРАММАТИКА: ПАДЕЖИ И ЧАСТИЦЫ
# ═══════════════════════════════════════════════════════════════════
GRAMMAR_CASES = {"loc": True, "acc": True, "gen": True, "poss": True}
GRAMMAR_PREP_LOC = "en"                   # в/на -> en
CASE_UMLAUT = {"o": "ö", "ô": "ö", "e": "ë", "a": "ä", "i": "ï", "u": "ü", "y": "ü"}
CASE_GEN = {"o": "a", "ô": "a", "e": "a", "i": "ī", "ï": "ī", "a": "ī", "y": "ī"}
GRAMMAR_INCEPT = "gë"                     # начинательная: gëlajdwï
GRAMMAR_INTERRUPT = "yl"                  # прерывистая: lajdylwï
GRAMMAR_PARTICLES = {                     # частицы объектных глаголов
    "nai": ("открыв", "включ", "зажиг", "подним"),
    "hei": ("закрыв", "выключ", "гас", "опуск"),
    "aus": ("запир", "замкн", "запира"),
}
INCEPT_TRIGGERS = ("начина", "начал", "начн")
INTERRUPT_TRIGGERS = ()

VOWELS = set("aoeäöëïüīôy")

TRASH_SKIPPED = 0
TRASH_RE = re.compile(r"[а-яё]|http", re.IGNORECASE)

RU_ENDINGS = (
    "ами", "ями", "ого", "ому", "ыми", "ими", "ешь", "ете", "ишь", "ите",
    "ая", "яя", "ое", "ее", "ые", "ие", "ой", "ый", "ий", "ем", "ом",
    "ам", "ах", "ов", "ев", "ей", "ия", "ью", "ть", "ся", "сь",
    "ла", "ло", "ли", "ы", "и", "а", "я", "о", "е", "у", "ю", "ь", "й"
)

# ═══════════════════════════════════════════════════════════════════
# УТИЛИТЫ
# ═══════════════════════════════════════════════════════════════════
def clean_text(text):
    text = text.lower().replace('ё', 'е')
    return re.sub(r"[^\w\s]", "", text).strip()

def tokenize(text):
    return re.findall(r"[\w'’]+", text.lower())

def strip_lang_label(text):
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

# ═══════════════════════════════════════════════════════════════════
# КОРПУС
# ═══════════════════════════════════════════════════════════════════
def parse_corpus_lines(text):
    global TRASH_SKIPPED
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
                    if TRASH_RE.search(content):
                        TRASH_SKIPPED += 1
                        continue
                    vel_lines.append(content)
                else:
                    current_lang = "en"
                    en_lines.append(content)
            else:
                if current_lang == "ru" and ru_lines:
                    ru_lines[-1] += " " + line
                elif current_lang == "vel" and vel_lines:
                    vel_lines[-1] += " " + line
                elif current_lang == "en" and en_lines:
                    en_lines[-1] += " " + line
        ru_lines = [strip_lang_label(x) for x in ru_lines if x.strip()]
        en_lines = [strip_lang_label(x) for x in en_lines if x.strip()]
        vel_lines = [strip_lang_label(x) for x in vel_lines if x.strip()]
        if vel_lines and (ru_lines or en_lines):
            blocks.append({"ru": ru_lines, "en": en_lines, "vel": vel_lines})
    return blocks

_DICT_SEP_RE = re.compile(r"^(.{1,60}?)\s*(?:=|—|–|\s-\s)\s*(.+)$")

def add_dict_entry(left, right):
    left_clean = clean_text(left)
    if not left_clean:
        return
    right = strip_lang_label(right.strip())
    if not right or TRASH_RE.search(right):
        return
    lang = "ru" if re.search(r"[а-яё]", left_clean) else "en"
    pd = PHRASE_DICT if lang == "ru" else EN_PHRASE_DICT
    sd = STRICT_DICT if lang == "ru" else EN_STRICT_DICT
    if left_clean not in pd:
        pd[left_clean] = right
        KNOWN_WORDS[lang].update(tokenize(left))
    lw = tokenize(left)
    rw = tokenize(right)
    if len(lw) == 1 and len(rw) == 1 and lw[0] not in sd:
        sd[lw[0]] = right

def parse_dict_lines(text):
    for line in text.splitlines():
        line = line.strip()
        if not line or len(line) < 5:
            continue
        m = _DICT_SEP_RE.match(line)
        if not m:
            continue
        left, right = m.group(1).strip(), m.group(2).strip()
        if ":" in left or not left or not right:
            continue
        add_dict_entry(left, right)

def build_phrase_word_dict():
    for pd, lang in ((PHRASE_DICT, "ru"), (EN_PHRASE_DICT, "en")):
        for key, val in pd.items():
            k_words = tokenize(key)
            v_words = tokenize(val)
            if len(k_words) < 2 or len(k_words) != len(v_words):
                continue
            for kw, vw in zip(k_words, v_words):
                if kw not in PHRASE_WORD_DICT:
                    PHRASE_WORD_DICT[kw] = vw
                    KNOWN_WORDS[lang].add(kw)

def train_engine():
    global LINE_BLOCKS
    for url in CORPUS_URLS:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            text = urllib.request.urlopen(req, timeout=15).read().decode("utf-8", "replace")
            blocks = parse_corpus_lines(text)
            LINE_BLOCKS = blocks

            for block in blocks:
                for line in block["ru"]:
                    KNOWN_WORDS["ru"].update(tokenize(line))
                for line in block["en"]:
                    KNOWN_WORDS["en"].update(tokenize(line))

                for r_line, v_line in zip(block["ru"], block["vel"]):
                    c_r = clean_text(r_line)
                    if not c_r or TRASH_RE.search(v_line):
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
                                if TRASH_RE.search(v_chunk):
                                    continue
                                GENERATED_NGRAMS[r_chunk][v_chunk] += 1

                for e_line, v_line in zip(block["en"], block["vel"]):
                    c_e = clean_text(e_line)
                    if not c_e or TRASH_RE.search(v_line):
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
                                if TRASH_RE.search(v_chunk):
                                    continue
                                EN_NGRAMS[e_chunk][v_chunk] += 1

            parse_dict_lines(text)
            return True
        except Exception as e:
            print(f"[NLP] ОШИБКА: {e}")
    return False

IS_LOADED = train_engine()

# ═══════════════════════════════════════════════════════════════════
# ПАРСЕР Velgrammar
# ═══════════════════════════════════════════════════════════════════
def _split_rule(line):
    for sep in (":", "→", "->", "=>"):
        if sep in line:
            l, r = line.split(sep, 1)
            return l.strip(), r.strip()
    return None, None

def _norm(s):
    return s.strip().lower().replace("ё", "е")

def parse_grammar(text):
    """Читает Velgrammar: спряжение, инфинитив, времена, мн.ч., отрицание,
    связки (состояние и место), падежи, частицы, акциональность."""
    global GRAMMAR_PLURAL_NOSUBJ, GRAMMAR_NEG, GRAMMAR_PAST_NROOT
    global GRAMMAR_PREP_LOC, GRAMMAR_INCEPT, GRAMMAR_INTERRUPT
    global GRAMMAR_NEG_EXIST
    rules = 0
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or line.startswith("//"):
            continue
        left, right = _split_rule(line)
        if not left or not right:
            continue
        u = left.upper().replace("Ё", "Е")

        # CONJ 1: ю, у, ем, им → ï
        m = re.match(r"^CONJ\s*([123])$", u)
        if m:
            lm = re.match(r"(.+?)\s*(?:->|→|=>)\s*(\S+)\s*$", right)
            if lm:
                endings = tuple(_norm(e) for e in re.split(r"[,;]+", lm.group(1)) if e.strip())
                letter = lm.group(2).strip()
                if endings and letter:
                    GRAMMAR_CONJ[m.group(1)] = (endings, letter)
                    rules += 1
            continue

        # INF: ть, ти, чь, т
        if u == "INF":
            sufs = [_norm(e) for e in re.split(r"[,;]+", right) if e.strip()]
            if sufs:
                GRAMMAR_INF_SUFFIXES[:] = sufs
                rules += 1
            continue

        # PAST IMP: n / PAST PERF: ns / PAST PL IMP: nz / PAST N_ROOT: m
        if u.startswith("PAST"):
            if "N_ROOT" in u or "NROOT" in u:
                GRAMMAR_PAST_NROOT = right.strip()
                rules += 1
            else:
                is_pl = bool(re.search(r"\bPL\b|\bМН\b", u))
                is_perf = bool(re.search(r"\bPERF\b|\bСОВ\b", u))
                GRAMMAR_PAST[("pl" if is_pl else "sg",
                              "perf" if is_perf else "imp")] = right.strip()
                rules += 1
            continue

        # FUT IMP: jü / FUT PERF: j / FUT PL IMP: jüz / FUT PL PERF: jz
        if u.startswith("FUT"):
            is_pl = bool(re.search(r"\bPL\b|\bМН\b", u))
            is_perf = bool(re.search(r"\bPERF\b|\bСОВ\b", u))
            GRAMMAR_FUT[("pl" if is_pl else "sg",
                         "perf" if is_perf else "imp")] = right.strip()
            rules += 1
            continue

        # PLURAL NOSUBJ: z
        if u.startswith("PLURAL"):
            GRAMMAR_PLURAL_NOSUBJ = right.strip()
            rules += 1
            continue

        # NEG: ajn
        if u == "NEG":
            GRAMMAR_NEG = right.strip()
            rules += 1
            continue

        # NEG_EXIST: najn  («нет» в месте/моменте)
        if "EXIST" in u:
            GRAMMAR_NEG_EXIST = right.strip()
            rules += 1
            continue

        # COPULA 1: wïllwï / COPULA LOC 1: 'nwï
        m = re.match(r"^COPULA(?:\s+LOC)?\s*([123])$", u)
        if m:
            person = m.group(1)
            if "LOC" in u:
                GRAMMAR_COPULA_LOC[person] = right.strip()
            else:
                GRAMMAR_COPULA[person] = right.strip()
            rules += 1
            continue

        # CASE LOC: umlaut / CASE ACC: w / CASE GEN: vowel / CASE POSS: n
        m = re.match(r"^CASE\s+(LOC|ACC|GEN|POSS|CLIPPED)$", u)
        if m:
            kind = m.group(1).lower()
            if kind == "clipped":
                GRAMMAR_CASES["clipped"] = bool(right.strip()) and right.strip() != "off"
            else:
                GRAMMAR_CASES[kind] = bool(right.strip()) and right.strip().lower() != "off"
            rules += 1
            continue

        # PREP LOC: en
        if u.startswith("PREP LOC") or u == "PREP_IN":
            GRAMMAR_PREP_LOC = right.strip()
            rules += 1
            continue

        # INCEPT: gë  /  INTERRUPT: yl
        if u.startswith("INCEPT"):
            GRAMMAR_INCEPT = right.strip().lstrip("-")
            rules += 1
            continue
        if u.startswith("INTERRUPT"):
            GRAMMAR_INTERRUPT = right.strip().strip("-")
            rules += 1
            continue

        # PARTICLE ON: nai  /  PARTICLE ON RU: открывать, включать
        m = re.match(r"^PARTICLE\s+(ON|OFF|LOCK)(?:\s+RU)?$", u)
        if m:
            name = {"ON": "nai", "OFF": "hei", "LOCK": "aus"}[m.group(1)]
            if "RU" in u:
                trig = tuple(_norm(t) for t in re.split(r"[,;]+", right) if t.strip())
                if trig:
                    GRAMMAR_PARTICLES[name] = trig
                    rules += 1
            else:
                # ключ меняется только если имя совпадает с текущим
                if name in GRAMMAR_PARTICLES:
                    rules += 1
            continue

        # Простая замена целого слова (обратная совместимость): ma -> mj
        if left.lower() != right.lower():
            GRAMMAR_RULES[left.lower()] = right.strip()
            rules += 1
    return rules

def load_grammar():
    for url in GRAMMAR_URLS:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            text = urllib.request.urlopen(req, timeout=15).read().decode("utf-8", "replace")
            n = parse_grammar(text)
            print(f"[NLP] Грамматика загружена: {n} правил")
            return True
        except Exception as e:
            print(f"[NLP] Грамматика не загрузилась: {e}")
    return False

GRAMMAR_LOADED = load_grammar()

# ═══════════════════════════════════════════════════════════════════
# МОРФОЛОГИЯ ГЛАГОЛА
# ═══════════════════════════════════════════════════════════════════
def apply_grammar(text):
    if not GRAMMAR_RULES or not text:
        return text
    return " ".join(GRAMMAR_RULES.get(t, t) for t in text.split(" "))

def replace_inf_letter(vel_word, letter):
    """Замена последней буквы инфинитива (o/ï) на букву лица."""
    idx = None
    for i, ch in enumerate(vel_word):
        if ch in ("o", "ï", "O", "Ï"):
            idx = i
    if idx is None:
        return None
    return vel_word[:idx] + letter + vel_word[idx + 1:]

def detect_ps(vel_inf):
    if vel_inf and vel_inf[-1] in ("ï", "Ï"):
        return "ï"
    return "o"

def past_nroot_form(vel):
    """Корень на -n в прошедшем: n перед w меняется на m, суффикс не ставится.
    kjanwï -> kjamwï."""
    idx = vel.rfind("w")
    if idx > 0 and vel[idx - 1] == "n":
        return vel[:idx - 1] + GRAMMAR_PAST_NROOT + vel[idx:]
    return None

def apply_past(vel_inf, perf):
    nroot = past_nroot_form(vel_inf)
    if nroot:
        if perf:
            return nroot + "s"          # kjanwï -> kjamwïs (сумел)
        return nroot                    # kjanwï -> kjamwï
    return vel_inf + GRAMMAR_PAST[("sg", "perf" if perf else "imp")]

def insert_yl(vel):
    """Прерывистая акциональность: -yl- перед w (lajdwï -> lajdylwï)."""
    idx = vel.rfind("w")
    if idx <= 0:
        return None
    return vel[:idx] + GRAMMAR_INTERRUPT + vel[idx:]

def build_verb_form(vel_inf, info, perf, nosub, ru_inf, gë=False, yl=False):
    """Собирает форму глагола Veljano из инфинитива по морфологической информации.
    Возвращает (vel_form, source_label)."""
    base = vel_inf
    if yl and GRAMMAR_INTERRUPT:
        yl_form = insert_yl(base)
        if yl_form:
            base = yl_form
    if gë and GRAMMAR_INCEPT:
        base = GRAMMAR_INCEPT + base
    ps = detect_ps(vel_inf)

    if info["tense"] == "past":
        if nosub and info["plural_form"]:
            vel = base + GRAMMAR_PAST.get(("pl", "perf" if perf else "imp"),
                                          GRAMMAR_PAST[("sg", "imp")])
            src = f"Ч2: Прошедшее ({ru_inf}) + мн.ч. без подлежащего"
        else:
            vel = apply_past(base, perf)
            src = f"Ч2: Прошедшее ({ru_inf})"
        return vel, src

    if perf:
        # совершенный вид в настоящем по-русски = будущее по смыслу
        if nosub and info["plural_form"]:
            vel = base + GRAMMAR_FUT.get(("pl", "perf"), GRAMMAR_FUT[("sg", "perf")])
            src = f"Ч3: Будущее ({ru_inf}) + мн.ч. без подлежащего"
        else:
            vel = base + GRAMMAR_FUT.get(("sg", "perf"), GRAMMAR_FUT[("sg", "perf")])
            src = f"Ч3: Будущее ({ru_inf})"
        return vel, src

    vel = replace_inf_letter(base, info["letter"])
    if vel is None:
        vel = base
    src = f"Ч: Спряжение ({ru_inf}, {info['person']} л.)"
    if nosub and info["plural_form"]:
        vel += GRAMMAR_PLURAL_NOSUBJ
        src += " + мн.ч. без подлежащего"
    return vel, src

# ═══════════════════════════════════════════════════════════════════
# ПАДЕЖИ СУЩЕСТВИТЕЛЬНЫХ
# ═══════════════════════════════════════════════════════════════════
def vel_umlaut(vel):
    """Местный падеж: последняя гласная получает диакритику (djomo -> djomö)."""
    if vel and vel[-1].lower() in CASE_UMLAUT:
        return vel[:-1] + CASE_UMLAUT[vel[-1].lower()]
    return vel

def vel_genitive(vel):
    """Родительный после najn/kajn: o/ô/e -> a, i/ï/a/y -> ī."""
    if vel and vel[-1].lower() in CASE_GEN:
        return vel[:-1] + CASE_GEN[vel[-1].lower()]
    return vel

def vel_accusative(vel, ps):
    """Винительный: последняя гласная -> wï (глагол на ï) / wo (глагол на o)."""
    if not vel:
        return vel
    end = "wï" if ps == "ï" else "wo"
    if vel[-1].lower() in VOWELS:
        return vel[:-1] + end
    return vel

def vel_possessive(vel):
    """Притяжательный: корень на -n -> -m, иначе +n (lenô -> lenön)."""
    if vel and vel[-1] == "n":
        return vel[:-1] + "m"
    return vel + "n"

def vel_clipped(vel):
    """Усечённая форма после предлогов: djomwo -> djomï."""
    if vel and vel[-1].lower() in VOWELS:
        return vel[:-1] + "ï"
    return vel

def make_object_verb(vel_noun, ps):
    """Объектный глагол из существительного: [корень] + w + PS
    (lëssïino -> lëssïnwo). Корень = слово без последней гласной."""
    if vel_noun and vel_noun[-1].lower() in VOWELS:
        return vel_noun[:-1] + "w" + ps
    return None

# ═══════════════════════════════════════════════════════════════════
# ГРАММАТИКА ПРЕДЛОЖЕНИЯ
# ═══════════════════════════════════════════════════════════════════
FUT_AUX = {"буду", "будешь", "будет", "будем", "будете", "будут"}
FUT_AUX_PLURAL = {"будем", "будете", "будут"}
SUBJ_PRONOUNS = {"я", "ты", "он", "она", "оно", "мы", "вы", "они"}
LOC_PREPS = {"в", "во", "на"}
NEG_WORD = "не"

PERF_PREFIXES = (
    "взо", "воз", "вос", "недо", "обо", "ото", "подо", "предо",
    "пере", "пред", "рас", "раз", "под", "про", "иза", "из",
    "до", "за", "на", "об", "от", "по", "с", "со", "у", "вы", "вз", "о"
)

PAST_ENDINGS = ("лась", "лось", "лись", "ла", "ло", "ли", "л")
PLURAL_CONJ_ENDINGS = ("ете", "ите", "ем", "им", "ут", "ют", "ат", "ят")

_CONJ_ALL = []

def build_conj_index():
    global _CONJ_ALL
    lst = []
    for person, (endings, letter) in GRAMMAR_CONJ.items():
        for e in endings:
            lst.append((e, person, letter))
    lst.sort(key=lambda t: len(t[0]), reverse=True)
    _CONJ_ALL = lst

build_conj_index()

def classify_ru_verb(word):
    """Определение формы русского глагола: прошедшее или настоящее/будущее.
    Возвращает {tense, stem, person, letter, plural_form} или None."""
    w = word
    if w.endswith("ся") or w.endswith("сь"):
        w = w[:-2]
        if len(w) < 3:
            return None
    for pe in PAST_ENDINGS:
        if w.endswith(pe) and len(w) - len(pe) >= 2:
            return {"tense": "past", "stem": w[:-len(pe)],
                    "person": None, "letter": None,
                    "plural_form": pe in ("ли", "лись")}
    for e, person, letter in _CONJ_ALL:
        if w.endswith(e) and len(w) - len(e) >= 2:
            return {"tense": "pres", "stem": w[:-len(e)], "person": person,
                    "letter": letter, "plural_form": e in PLURAL_CONJ_ENDINGS}
    return None

def find_inf(stem):
    """Основа -> инфинитив: 'дела' -> 'делать'. Совершенный вид определяется
    по приставке: если её вариант без приставки тоже есть в словаре."""
    for cand in [stem + suf for suf in GRAMMAR_INF_SUFFIXES]:
        if cand in PHRASE_DICT:
            perf = False
            for p in PERF_PREFIXES:
                if cand.startswith(p) and len(cand) > len(p) + 2:
                    stripped = cand[len(p):]
                    if any(stripped + suf in PHRASE_DICT for suf in GRAMMAR_INF_SUFFIXES):
                        perf = True
                    break
            return cand, PHRASE_DICT[cand], perf
    for p in PERF_PREFIXES:
        if stem.startswith(p) and len(stem) > len(p) + 2:
            sub = find_inf(stem[len(p):])
            if sub:
                return sub[0], sub[1], True
    return None

NOUN_RESTORE = (
    ("ами", "а"), ("ями", "я"), ("ов", ""), ("ев", ""), ("ей", "я"),
    ("ах", ""), ("ях", ""), ("ам", ""), ("ям", ""),
    ("ом", ""), ("ем", ""), ("ой", "а"), ("ый", ""), ("ий", ""),
    ("у", ""), ("ю", ""), ("ы", "а"), ("и", "а"), ("и", "я"),
    ("е", ""), ("а", ""), ("я", ""),
)

def find_noun_base(word):
    """Находит словарную (именительную) форму существительного:
    'доме' -> 'дом', 'мамы' -> 'мама'. Возвращает (ru_base, vel) или (None, None)."""
    if not word:
        return None, None
    if word in PHRASE_DICT:
        return word, PHRASE_DICT[word]
    for suf, add in NOUN_RESTORE:
        if word.endswith(suf) and len(word) - len(suf) >= 2:
            stem = word[:-len(suf)]
            for cand in (stem + add, stem):
                if cand in PHRASE_DICT:
                    return cand, PHRASE_DICT[cand]
    for cut in range(len(word), 2, -1):
        s = word[:cut]
        if s in PHRASE_DICT:
            return s, PHRASE_DICT[s]
    return None, None

def is_likely_genitive_ru(word):
    """Похоже ли русское слово на форму род.п. (чей?): 'мамы', 'мамы', 'столов'."""
    if not word or word in KNOWN_WORDS["ru"] or len(word) < 3:
        return False
    for suf in ("ов", "ев", "ей"):
        if word.endswith(suf) and len(word) - len(suf) >= 2:
            stem = word[:-len(suf)]
            if stem in KNOWN_WORDS["ru"] or (stem + "а") in KNOWN_WORDS["ru"] \
                    or (stem + "я") in KNOWN_WORDS["ru"]:
                return True
    if word.endswith(("ы", "и")):
        stem = word[:-1]
        if stem in KNOWN_WORDS["ru"] or (stem + "а") in KNOWN_WORDS["ru"] \
                or (stem + "я") in KNOWN_WORDS["ru"]:
            return True
    return False

def particle_for_sentence(words):
    """Подбирает частицу объектного глагола по русским глаголам в фразе.
    Возвращает ('nai'|'hei'|'aus', ru_trigger) или (None, None)."""
    for w in words:
        for name, trig in GRAMMAR_PARTICLES.items():
            for t in trig:
                if len(t) >= 4 and (w.startswith(t) or t.startswith(w)):
                    return name, t
    return None, None

def find_incept_before(words, i):
    """Есть ли маркер начала (начинаю/начал/начн...) перед глаголом на позиции i."""
    for j in range(i):
        for st in INCEPT_TRIGGERS:
            if words[j].startswith(st):
                return True
    return False

def find_interrupt_before(words, i):
    for j in range(i):
        for st in INTERRUPT_TRIGGERS:
            if words[j].startswith(st):
                return True
    return False

def translate_ru_sentence(words):
    """Грамматический перевод русской фразы. Каждый применённый пункт
    грамматики появляется отдельным источником (Ч.., П1..):
    - Ч:   спряжение по лицу (настоящее);
    - Ч2:  прошедшее n/ns, корень на -n -> -m;
    - Ч3:  будущее j/jü (в т.ч. буду + инфинитив), сов. вид j;
    - Ч4:  мн.ч. без подлежащего (+z / nz / nsyz / jz / jüz);
    - Ч5:  связка (состояние wïllwï- / место 'nwï-формы);
    - Ч6:  отрицание ajn слитно;
    - П1:  предлог места в/на -> en;
    - П2:  местный падеж (диакритика последней гласной);
    - П3:  родительный после «нет» (o/e -> a, i/a -> ī);
    - П4:  винительный (последняя гласная -> wo/wï по глаголу);
    - П5:  притяжательный (+n, корень n -> m);
    - Ч7:  частицы объектных глаголов (nai/hei/aus);
    - Ч8:  начинательная gë-;
    - Ч9:  прерывистая -yl-."""
    n = len(words)
    verb_info = [classify_ru_verb(w) for w in words]

    fut_imp = {}
    for i, w in enumerate(words):
        if w in FUT_AUX and i + 1 < n \
                and any(words[i + 1].endswith(s) for s in GRAMMAR_INF_SUFFIXES):
            fut_imp[i + 1] = w in FUT_AUX_PLURAL

    def subject_before(i):
        for w in words[:i]:
            if w == NEG_WORD or w in FUT_AUX or w in LOC_PREPS \
                    or any(w.startswith(st) for st in INCEPT_TRIGGERS):
                continue
            return True
        return False

    items = []
    for i, w in enumerate(words):
        # аналитическое будущее: буду + инфинитив
        if i in fut_imp:
            plural_aux = fut_imp[i]
            nosub = not subject_before(i)
            inf = find_inf(w[:-len("ть")] if w.endswith("ть") else w) \
                  if not w.endswith(GRAMMAR_INF_SUFFIXES[0]) else None
            # прямой поиск инфинитива в словаре
            vel_inf = PHRASE_DICT.get(w)
            if vel_inf:
                if plural_aux and nosub:
                    vel = vel_inf + GRAMMAR_FUT.get(("pl", "imp"), GRAMMAR_FUT[("sg", "imp")])
                    src = f"Ч3: Будущее ({w}) + мн.ч. без подлежащего"
                else:
                    vel = vel_inf + GRAMMAR_FUT[("sg", "imp")]
                    src = f"Ч3: Будущее ({w})"
                items.append({"ru": w, "vel": vel, "src": src, "is_verb": True,
                              "ps": detect_ps(vel_inf)})
                continue
        info = verb_info[i]
        if info:
            inf = find_inf(info["stem"])
            if inf:
                ru_inf, vel_inf, perf = inf
                nosub = not subject_before(i)
                gë = find_incept_before(words, i)
                yl = find_interrupt_before(words, i)
                vel, src = build_verb_form(vel_inf, info, perf, nosub, ru_inf, gë, yl)
                if gë:
                    src += " + Ч8: Начинательная (gë-)"
                if yl:
                    src += " + Ч9: Прерывистая (-yl-)"
                items.append({"ru": w, "vel": vel, "src": src, "is_verb": True,
                              "ps": detect_ps(vel_inf)})
                continue
        items.append({"ru": w, "vel": None, "src": None, "is_verb": False})

    # Ч6: отрицание — «не» перед глаголом уходит, ajn- прилипает к глаголу
    for idx, it in enumerate(items):
        if it["ru"] == NEG_WORD and idx + 1 < len(items) and items[idx + 1]["is_verb"] \
                and items[idx + 1]["vel"]:
            it["skip"] = True
            items[idx + 1]["vel"] = (GRAMMAR_NEG or "ajn") + items[idx + 1]["vel"]
            items[idx + 1]["src"] = (items[idx + 1]["src"] or "") + " + Ч6: Отрицание"

    # Ч5: нулевая связка (только после местоимения-подлежащего)
    has_verb = any(it["is_verb"] for it in items)
    if not has_verb and n >= 2 and words[0] in SUBJ_PRONOUNS:
        person = "1" if words[0] == "я" else "2" if words[0] == "ты" else "3"
        neg_cop = n > 1 and words[1] == NEG_WORD
        # есть ли локация: «я в доме» -> связка места 'nwï
        is_loc = n > 1 and words[1] in LOC_PREPS
        if is_loc:
            cop = GRAMMAR_COPULA_LOC.get(person, GRAMMAR_COPULA_LOC["3"])
            cop_src = "Ч5: Связка места"
        else:
            cop = GRAMMAR_COPULA.get(person, GRAMMAR_COPULA["3"])
            cop_src = "Ч5: Связка (состояние)"
        if neg_cop:
            cop = (GRAMMAR_NEG or "ajn") + cop
            cop_src += " + Ч6: Отрицание"
            for it in items:
                if it["ru"] == NEG_WORD:
                    it["skip"] = True
                    break
        items.insert(1, {"ru": "", "vel": cop, "src": cop_src, "is_verb": False})

    # П1-П4: падежи
    particle, _ptrig = particle_for_sentence(words)
    for i, it in enumerate(items):
        ru = it["ru"]
        if ru in LOC_PREPS and GRAMMAR_CASES.get("loc") \
                and i + 1 < len(items) and not items[i + 1]["is_verb"] \
                and items[i + 1]["ru"] not in SUBJ_PRONOUNS \
                and items[i + 1]["ru"] != NEG_WORD:
            it["vel"] = GRAMMAR_PREP_LOC or "en"
            it["src"] = "П1: Предлог места"
            items[i + 1]["case"] = "loc"
        elif ru == "нет" and GRAMMAR_CASES.get("gen") \
                and i + 1 < len(items) and not items[i + 1]["is_verb"]:
            it["vel"] = GRAMMAR_NEG_EXIST or "najn"
            it["src"] = "П3: Najn (нет)"
            items[i + 1]["case"] = "gen"
        elif it["is_verb"] and it.get("vel") and GRAMMAR_CASES.get("acc") \
                and i + 1 < len(items) and not items[i + 1]["is_verb"] \
                and items[i + 1]["ru"] not in SUBJ_PRONOUNS \
                and items[i + 1]["ru"] not in LOC_PREPS \
                and items[i + 1]["ru"] != NEG_WORD and items[i + 1]["ru"] != "нет":
            items[i + 1]["case"] = "acc"
            items[i + 1]["ps"] = it.get("ps", "o")
            if particle:
                items[i + 1]["particle"] = particle

    # П5: притяжательный — «дом мамы»
    for i, it in enumerate(items):
        if it.get("case") or it["is_verb"] or not it["ru"] or i == 0:
            continue
        prev = items[i - 1]
        if is_likely_genitive_ru(it["ru"]) and not prev["is_verb"] \
                and prev["ru"] not in LOC_PREPS and prev["ru"] != "нет" \
                and GRAMMAR_CASES.get("poss"):
            it["case"] = "poss"

    # Рендер
    final = []
    sources_used = set()
    for it in items:
        if it.get("skip"):
            continue
        vel = it["vel"]
        src = it["src"]
        ru = it["ru"]
        if vel is None and ru:
            base, base_vel = find_noun_base(ru)
            if base_vel:
                vel = base_vel
                src = f"А: Словарь ({base})"
            else:
                translated, s = _translate_one_word(ru, "ru")
                if translated:
                    vel = translated
                    src = s
                else:
                    final.append(ru)
                    sources_used.add("Не найдено")
                    continue
        if vel:
            case = it.get("case")
            if case == "loc":
                new_vel = vel_umlaut(vel)
                if new_vel != vel:
                    src = (src or "") + " + П2: Местный падеж"
                vel = new_vel
            elif case == "gen":
                new_vel = vel_genitive(vel)
                if new_vel != vel:
                    src = (src or "") + " + П3: Родительный"
                vel = new_vel
            elif case == "acc":
                new_vel = vel_accusative(vel, it.get("ps", "o"))
                if new_vel != vel:
                    src = (src or "") + " + П4: В.п."
                vel = new_vel
                if it.get("particle"):
                    vel = vel + " " + it["particle"]
                    src = (src or "") + f" + Ч7: Частица {it['particle']}"
            elif case == "poss":
                new_vel = vel_possessive(vel)
                if new_vel != vel:
                    src = (src or "") + " + П5: Притяжательный"
                vel = new_vel
            final.append(vel)
            sources_used.add(src)
    return final, sources_used

# ═══════════════════════════════════════════════════════════════════
# ФОРМА ПО ПОЛУ
# ═══════════════════════════════════════════════════════════════════
_GENDER_BOUND_L = r"(?<![\wÏï])"
_GENDER_BOUND_R = r"(?![\wÏï])"

def apply_gender(text, gender):
    if not text or gender not in ("male", "female"):
        return text, None
    repl = "Ïj" if gender == "male" else "Jï"
    new_text, cnt = re.subn(_GENDER_BOUND_L + r"[Ïï]" + _GENDER_BOUND_R, repl, text)
    if cnt:
        return new_text, repl
    return text, None

# ═══════════════════════════════════════════════════════════════════
# СЛОВАРИ PYTHON И ЛОКАЛЬНЫЕ ФАЙЛЫ, ИНДЕКС КОРНЕЙ
# ═══════════════════════════════════════════════════════════════════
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

def load_local_dict_files():
    for fname in ("dictionary.txt", "Dictionary.txt", "dict.txt", "DICT.txt"):
        if os.path.exists(fname):
            try:
                with open(fname, encoding="utf-8") as f:
                    parse_dict_lines(f.read())
            except Exception as e:
                print(f"[NLP] Не удалось прочитать {fname}: {e}")

load_local_dict_files()
KNOWN_WORDS["ru"].update(PY_DICT.keys())
build_phrase_word_dict()

def build_stem_index():
    sources = [PHRASE_DICT, PY_DICT, PHRASE_WORD_DICT, STRICT_DICT]
    for src in sources:
        for key, val in src.items():
            words = tokenize(key)
            if len(words) != 1:
                continue
            w = words[0]
            STEM_INDEX.setdefault(w, val)
            for ending in RU_ENDINGS:
                if w.endswith(ending) and len(w) - len(ending) >= 3:
                    STEM_INDEX.setdefault(w[:-len(ending)], val)

build_stem_index()

def detect_lang(text):
    if re.search(r"[а-яА-ЯёЁ]", text):
        return "ru"
    if re.search(r"[a-zA-Z]", text):
        return "en"
    return "ru"

EN_ENDINGS = ("ing", "ies", "ed", "es", "est", "er", "ly", "s")
RU_PREFIXES = ("под", "пере", "при", "про", "раз", "рас", "за", "на", "по", "вы", "до", "об", "от", "не", "с", "о", "у")
EN_PREFIXES = ("over", "under", "dis", "mis", "un", "re")

TRANSLIT_PAIRS = [
    ("shch", "щ"), ("zh", "ж"), ("ch", "ч"), ("sh", "ш"), ("ya", "я"),
    ("yu", "ю"), ("ts", "ц"), ("yo", "е"), ("a", "а"), ("b", "б"),
    ("v", "в"), ("g", "г"), ("d", "д"), ("e", "е"), ("z", "з"),
    ("i", "и"), ("k", "к"), ("l", "л"), ("m", "м"), ("n", "н"),
    ("o", "о"), ("p", "п"), ("r", "р"), ("s", "с"), ("t", "т"),
    ("u", "у"), ("f", "ф"), ("h", "х"), ("c", "к"), ("j", "й"),
    ("w", "в"), ("y", "ы"), ("q", "к"), ("x", "кс")
]

def translit_to_ru(word):
    result = ""
    i = 0
    while i < len(word):
        for lat, cyr in TRANSLIT_PAIRS:
            if word.startswith(lat, i):
                result += cyr
                i += len(lat)
                break
        else:
            return None
    return result

_KB_ROWS = ["йцукенгшщзхъ", "фывапролджэ", "ячсмитьбю",
            "qwertyuiop", "asdfghjkl", "zxcvbnm"]
KB_ADJ = defaultdict(set)
for _row in _KB_ROWS:
    for _i, _ch in enumerate(_row):
        if _i > 0:
            KB_ADJ[_ch].add(_row[_i - 1])
        if _i < len(_row) - 1:
            KB_ADJ[_ch].add(_row[_i + 1])

LAYOUT_MAP = str.maketrans(
    "qwertyuiop[]asdfghjkl;'zxcvbnm,./",
    "йцукенгшщзхъфывапролджэячсмитьбю."
)

# ═══════════════════════════════════════════════════════════════════
# ШАГИ ПЕРЕВОДА
# ═══════════════════════════════════════════════════════════════════
def step_a(query, lang="ru"):
    q_clean = clean_text(query)
    pd = PHRASE_DICT if lang == "ru" else EN_PHRASE_DICT
    sd = STRICT_DICT if lang == "ru" else EN_STRICT_DICT
    if q_clean in pd:
        return pd[q_clean], "А: Точная фраза"
    if q_clean in sd:
        return sd[q_clean], "А: Строгий словарь"
    if q_clean in PHRASE_WORD_DICT:
        return PHRASE_WORD_DICT[q_clean], "А: Слово из фразы"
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

def step_conjugate(target_word, lang="ru"):
    """Ч: грамматическое спряжение одного слова (без контекста предложения).
    'делаю' -> делай+ть = делать -> djawo -> djawï."""
    if lang != "ru" or not GRAMMAR_CONJ or len(target_word) < 3:
        return None, None
    info = classify_ru_verb(target_word)
    if not info or info["tense"] != "pres":
        return None, None
    inf = find_inf(info["stem"])
    if not inf:
        return None, None
    ru_inf, vel_inf, _perf = inf
    vel = replace_inf_letter(vel_inf, info["letter"])
    if vel:
        return vel, f"Ч: Спряжение ({ru_inf}, {info['person']} л.)"
    return None, None

def step_typo(target_word, lang="ru"):
    if len(target_word) < 3:
        return None, None
    known = KNOWN_WORDS[lang]
    limit = 1 if len(target_word) <= 5 else 2
    best, best_d = None, None
    for kw in known:
        if abs(len(kw) - len(target_word)) > 2:
            continue
        d = levenshtein_distance(target_word, kw)
        if d == 0 or d > limit:
            continue
        if best is None or d < best_d or (d == best_d and len(kw) > len(best)):
            best, best_d = kw, d
    if best:
        res, _ = _core_translate(best, lang)
        if res:
            return res, f"К: Исправление опечатки ({target_word} → {best})"
    return None, None

def step_keyboard(target_word, lang="ru"):
    if len(target_word) < 3:
        return None, None
    known = KNOWN_WORDS[lang]
    for i, ch in enumerate(target_word):
        for nb in KB_ADJ.get(ch, ()):
            cand = target_word[:i] + nb + target_word[i + 1:]
            if cand in known:
                res, _ = _core_translate(cand, lang)
                if res:
                    return res, f"С: Соседняя клавиша ({target_word} → {cand})"
    return None, None

def step_layout(target_word, lang="ru"):
    fixed = target_word.translate(LAYOUT_MAP)
    if fixed == target_word or not re.search(r"[а-яё]", fixed):
        return None, None
    res, _ = _core_translate(fixed, lang)
    if res:
        return res, f"Л: Исправление раскладки ({target_word} → {fixed})"
    return None, None

def step_translit(target_word, lang="ru"):
    if lang != "ru" or not re.search(r"[a-z]", target_word):
        return None, None
    fixed = translit_to_ru(target_word)
    if not fixed or fixed == target_word:
        return None, None
    if fixed in KNOWN_WORDS["ru"]:
        res, _ = _core_translate(fixed, "ru")
        if res:
            return res, f"Т: Транслитерация ({target_word} → {fixed})"
    return None, None

def step_root(target_word, lang="ru"):
    if len(target_word) < 3:
        return None, None
    for ending in RU_ENDINGS:
        if target_word.endswith(ending) and len(target_word) - len(ending) >= 3:
            stem = target_word[:-len(ending)]
            if stem in STEM_INDEX:
                return STEM_INDEX[stem], f"И: Поиск по корню ({target_word} → {stem})"
    for cut in range(len(target_word) - 1, 2, -1):
        stem = target_word[:cut]
        if stem in STEM_INDEX:
            return STEM_INDEX[stem], f"И: Поиск по корню ({target_word} → {stem})"
    known = KNOWN_WORDS[lang]
    cands = [k for k in known if k.startswith(target_word) and len(k) > len(target_word) + 1]
    cands.sort(key=len)
    for c in cands[:5]:
        res, _ = _core_translate(c, lang)
        if res:
            return res, f"И: Поиск по корню ({target_word} → {c})"
    return None, None

def step_variants(target_word, lang="ru"):
    if len(target_word) < 4:
        return None, None
    endings = RU_ENDINGS if lang == "ru" else EN_ENDINGS
    known = KNOWN_WORDS[lang]
    candidates = set()
    for e in endings:
        if target_word.endswith(e) and len(target_word) - len(e) >= 3:
            stem = target_word[:-len(e)]
            for e2 in endings:
                cand = stem + e2
                if cand in known:
                    candidates.add(cand)
    for cand in sorted(candidates, key=len):
        res, _ = _core_translate(cand, lang)
        if res:
            return res, f"Н: Подбор формы ({target_word} → {cand})"
    return None, None

def step_prefix(target_word, lang="ru"):
    prefixes = RU_PREFIXES if lang == "ru" else EN_PREFIXES
    for p in prefixes:
        if target_word.startswith(p) and len(target_word) - len(p) >= 3:
            stem = target_word[len(p):]
            if stem in KNOWN_WORDS[lang]:
                res, _ = _core_translate(stem, lang)
                if res:
                    return res, f"О: Отсечение приставки ({target_word} → {stem})"
    return None, None

def step_en_endings(target_word, lang="ru"):
    if lang != "en":
        return None, None
    for e in EN_ENDINGS:
        stem = None
        if e == "ies" and target_word.endswith("ies") and len(target_word) > 4:
            stem = target_word[:-3] + "y"
        elif target_word.endswith(e) and len(target_word) - len(e) >= 3:
            stem = target_word[:-len(e)]
        if stem and stem in KNOWN_WORDS["en"]:
            res, _ = _core_translate(stem, "en")
            if res:
                return res, f"П: Английское окончание ({target_word} → {stem})"
    return None, None

def step_double_letter(target_word, lang="ru"):
    if len(target_word) < 3:
        return None, None
    fixed = re.sub(r"(.)\1+", r"\1", target_word)
    if fixed == target_word:
        return None, None
    if fixed in KNOWN_WORDS[lang]:
        res, _ = _core_translate(fixed, lang)
        if res:
            return res, f"Ц: Удвоенные буквы ({target_word} → {fixed})"
    return None, None

def step_partial_dict(target_word, lang="ru"):
    if len(target_word) < 4:
        return None, None
    pd = PHRASE_DICT if lang == "ru" else EN_PHRASE_DICT
    contains = [k for k in pd if len(k) >= 3 and k in target_word]
    contains.sort(key=len, reverse=True)
    for k in contains[:3]:
        return pd[k], f"У: Поиск по подстроке ({target_word} ∋ {k})"
    inside = [k for k in pd if len(k) >= 4 and target_word in k and clean_text(k) != target_word]
    inside.sort(key=len)
    for k in inside[:3]:
        return pd[k], f"У: Поиск по подстроке ({target_word} ⊂ {k})"
    return None, None

def step_fuzzy_phrase(target_word, lang="ru"):
    if len(target_word) < 4:
        return None, None
    pd = PHRASE_DICT if lang == "ru" else EN_PHRASE_DICT
    limit = 1 if len(target_word) <= 6 else 2
    best, best_d = None, None
    for k, v in pd.items():
        if abs(len(k) - len(target_word)) > 2:
            continue
        d = levenshtein_distance(target_word, k)
        if d <= limit and (best is None or d < best_d):
            best, best_d = v, d
    if best:
        return best, "Р: Нечёткий поиск по фразам"
    return None, None

def step_split(target_word, lang="ru"):
    if len(target_word) < 6:
        return None, None
    known = KNOWN_WORDS[lang]
    for i in range(3, len(target_word) - 2):
        left, right = target_word[:i], target_word[i:]
        if left in known and right in known:
            res_l, _ = _core_translate(left, lang)
            res_r, _ = _core_translate(right, lang)
            if res_l and res_r:
                return f"{res_l} {res_r}", f"М: Разбор сложного слова ({left}+{right})"
    return None, None

def step_align_general(target_word, lang="ru"):
    votes = Counter()
    for block in LINE_BLOCKS:
        src_lines = block["ru"] if lang == "ru" else block["en"]
        for s_line, v_line in zip(src_lines, block["vel"]):
            s_words = tokenize(s_line)
            v_words = tokenize(v_line)
            if target_word in s_words and s_words and v_words:
                idx = s_words.index(target_word)
                if len(s_words) > 1:
                    pos = round(idx * (len(v_words) - 1) / (len(s_words) - 1))
                else:
                    pos = 0
                if 0 <= pos < len(v_words):
                    votes[v_words[pos]] += 1
    if votes:
        return votes.most_common(1)[0][0], "Ф: Пропорциональное выравнивание"
    return None, None

def step_context_vote(target_word, lang="ru"):
    votes = Counter()
    for block in LINE_BLOCKS:
        src_lines = block["ru"] if lang == "ru" else block["en"]
        for s_line, v_line in zip(src_lines, block["vel"]):
            s_words = tokenize(s_line)
            v_words = tokenize(v_line)
            if target_word in s_words:
                known_tokens = set()
                ok = True
                for sw in s_words:
                    if sw == target_word:
                        continue
                    res, _ = step_a(sw, lang)
                    if res:
                        known_tokens.update(tokenize(res))
                    else:
                        ok = False
                        break
                if ok:
                    rest = [v for v in v_words if v not in known_tokens]
                    for t in rest:
                        votes[t] += 1
    if votes:
        return votes.most_common(1)[0][0], "Х: Голосование по контексту"
    return None, None

CORE_STEPS = [step_a, step_v, step_g, step_d, step_ngram]
FULL_STEPS = CORE_STEPS + [
    step_conjugate,       # Ч — грамматическое спряжение (выше угадываний!)
    step_variants,        # Н
    step_double_letter,   # Ц
    step_prefix,          # О
    step_en_endings,      # П
    step_translit,        # Т
    step_root,            # И
    step_partial_dict,    # У
    step_split,           # М
    step_typo,            # К
    step_keyboard,        # С
    step_layout,          # Л
    step_fuzzy_phrase,    # Р
    step_align_general,   # Ф
    step_context_vote,    # Х
    step_stem,            # З
    step_e,               # Е
]

def _run_steps(word, primary_lang, steps):
    other_lang = "en" if primary_lang == "ru" else "ru"
    for try_lang in (primary_lang, other_lang):
        for step in steps:
            try:
                res, src = step(word, try_lang)
            except Exception:
                res, src = None, None
            if res:
                return clean_translation(res), src
    return None, None

def _core_translate(word, primary_lang):
    return _run_steps(word, primary_lang, CORE_STEPS)

def _translate_one_word(word, primary_lang):
    return _run_steps(word, primary_lang, FULL_STEPS)

# ═══════════════════════════════════════════════════════════════════
# ГЛАВНАЯ ЛОГИКА ПЕРЕВОДА
# ═══════════════════════════════════════════════════════════════════
def _collect_fixes(sources_used):
    fixes = []
    for s in sources_used:
        m = re.search(r"(\S+)\s*→\s*(\S+)", s)
        if m:
            fixes.append(f"{m.group(1)} → {m.group(2)}")
    return fixes

def _finish(text, sources_used, gender, as_sorted=False):
    result_text = apply_grammar(text)
    result_text, gform = apply_gender(result_text, gender)
    warning = None
    corrected = None
    fixes = _collect_fixes(sources_used)
    if fixes:
        corrected = ", ".join(fixes)
        warning = "В слове найдена опечатка или корень — переведено по исправленному варианту."
    elif not sources_used or sources_used == {"Не найдено"}:
        warning = "Перевод не найден."
    out = {
        "translation": clean_translation(result_text),
        "source": " + ".join(sorted(sources_used) if as_sorted else sources_used),
        "warning": warning,
        "corrected": corrected,
    }
    if gform:
        out["gender_applied"] = gform
    return out

def translate_logic(query, gender=None):
    raw = query.strip()
    if not raw:
        return {"translation": "", "source": ""}

    q_clean = clean_text(raw)
    if not q_clean:
        return {"translation": raw, "source": "Нет букв"}

    lang = detect_lang(raw)
    other_lang = "en" if lang == "ru" else "ru"

    # 1) Целая фраза в словаре
    for try_lang in (lang, other_lang):
        res, src = step_a(raw, try_lang)
        if res:
            final = clean_translation(res)
            final = apply_grammar(final)
            final, gform = apply_gender(final, gender)
            out = {"translation": final, "source": src}
            if gform:
                out["gender_applied"] = gform
            return out

    words = q_clean.split()

    # 2) Русская фраза — грамматический движок
    if lang == "ru" and len(words) > 1:
        final_words, sources_used = translate_ru_sentence(words)
        return _finish(" ".join(final_words), sources_used, gender, as_sorted=True)

    # 3) Английская фраза / разложение по фразам
    if len(words) > 1:
        for try_lang in (lang, other_lang):
            res, src = step_b(q_clean, try_lang)
            if res:
                final = clean_translation(res)
                final = apply_grammar(final)
                final, gform = apply_gender(final, gender)
                out = {"translation": final, "source": src}
                if gform:
                    out["gender_applied"] = gform
                return out

    # 4) Пословно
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

    if not any("Е: Поиск по похожести" in s for s in sources_used) \
            and sources_used == {"Не найдено"}:
        pass
    return _finish(" ".join(final_words), sources_used, gender)

# ═══════════════════════════════════════════════════════════════════
# МАРШРУТЫ
# ═══════════════════════════════════════════════════════════════════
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
    gender = data.get("gender")
    if gender not in ("male", "female"):
        gender = None
    return jsonify(translate_logic(data.get("word", ""), gender))

@app.route("/api/debug")
def debug():
    word = clean_text(request.args.get("word", "бел"))
    stems = {}
    for cut in range(len(word), 2, -1):
        s = word[:cut]
        if s in STEM_INDEX:
            stems[s] = STEM_INDEX[s]
    base, base_vel = find_noun_base(word)
    return jsonify({
        "IS_LOADED": IS_LOADED,
        "грамматика_загружена": GRAMMAR_LOADED,

        # --- грамматика: глаголы ---
        "спряжение_лиц": {
            f"{p} л.": {"окончания": list(e), "буква": l}
            for p, (e, l) in GRAMMAR_CONJ.items()
        },
        "суффиксы_инфинитива": GRAMMAR_INF_SUFFIXES,
        "мнч_без_подлежащего": GRAMMAR_PLURAL_NOSUBJ,
        "прошедшее": {f"{k[0]}/{k[1]}": v for k, v in GRAMMAR_PAST.items()},
        "будущее": {f"{k[0]}/{k[1]}": v for k, v in GRAMMAR_FUT.items()},
        "прошедшее_корень_n": GRAMMAR_PAST_NROOT,
        "отрицание": GRAMMAR_NEG,
        "связка_состояние": GRAMMAR_COPULA,
        "связка_место": GRAMMAR_COPULA_LOC,
        "нет_есть": GRAMMAR_NEG_EXIST,
        "начинательная": GRAMMAR_INCEPT,
        "прерывистая": GRAMMAR_INTERRUPT,

        # --- грамматика: падежи и частицы ---
        "падежи_включены": GRAMMAR_CASES,
        "предлог_места": GRAMMAR_PREP_LOC,
        "частицы": {k: list(v) for k, v in GRAMMAR_PARTICLES.items()},

        # --- база ---
        "отброшено_мусора": TRASH_SKIPPED,
        "блоков_корпуса": len(LINE_BLOCKS),
        "словарь_фраз_ru": len(PHRASE_DICT),
        "словарь_слов_ru": len(STRICT_DICT),
        "слов_из_фраз": len(PHRASE_WORD_DICT),
        "словарь_фраз_en": len(EN_PHRASE_DICT),
        "словарь_слов_en": len(EN_STRICT_DICT),
        "словарь_Python": len(PY_DICT),
        "known_ru": len(KNOWN_WORDS["ru"]),
        "known_en": len(KNOWN_WORDS["en"]),
        "индекс_корней": len(STEM_INDEX),

        # --- разбор слова ---
        "запрошенное_слово": word,
        "есть_в_PHRASE_DICT": word in PHRASE_DICT,
        "есть_в_STRICT_DICT": word in STRICT_DICT,
        "есть_в_словах_из_фраз": word in PHRASE_WORD_DICT,
        "есть_в_PY_DICT": word in PY_DICT,
        "форма_существительного": {"основа": base, "перевод": base_vel},
        "корни_найдены": stems,
    })

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))
