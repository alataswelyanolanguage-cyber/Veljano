from flask import Flask, render_template_string, request, jsonify
from collections import Counter, defaultdict
from difflib import SequenceMatcher
import urllib.request
import re
import os

app = Flask(__name__)

CORPUS_URLS = [
    "https://raw.githubusercontent.com/alataswelyanolanguage-cyber/Veljano/master/Textvel.txt",
]
CACHE_FILE = "corpus_cache.txt"
RU_STEM_LEN = 4  # длина корня для морфологии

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
  .wrap { width: 100%; max-width: 640px; }
  .card { background: #fff; padding: 25px; border-radius: 15px; box-shadow: 0 10px 30px rgba(0,0,0,0.2); }
  input { width: 100%; padding: 14px; margin-bottom: 15px; border: 2px solid #e0e0e0; border-radius: 10px; font-size: 16px; outline: none; }
  input:focus { border-color: #667eea; }
  button { width: 100%; padding: 14px; background: linear-gradient(135deg, #667eea, #764ba2); color: #fff; border: none; border-radius: 10px; cursor: pointer; font-size: 16px; font-weight: bold; margin-bottom: 10px; }
  .result { margin-top: 15px; padding: 15px; background: #f7f8ff; border-radius: 10px; display: none; line-height: 1.5; }
  .result.show { display: block; }
  .word { font-size: 24px; font-weight: bold; color: #764ba2; white-space: pre-wrap; margin-bottom: 5px;}
  .warning { color: #d97706; font-size: 13px; font-weight: bold; margin-top: 8px; }
  .source { font-size: 12px; color: #888; margin-top: 5px; font-style: italic; }
  .variants { margin-top: 8px; }
  .variant { font-size: 14px; color: #444; padding: 3px 0; }
  .variant b { color: #764ba2; }
  .conf { color: #2e7d32; font-size: 12px; }
  .details { margin-top: 10px; border-top: 1px dashed #ddd; padding-top: 8px; }
  .row { font-size: 13px; color: #555; padding: 2px 0; }
  .row .ok { color: #2e7d32; font-weight: bold; }
  .row .bad { color: #c62828; }
  .row .src { color: #999; font-size: 11px; }
  .bar { height: 6px; background: #eee; border-radius: 3px; margin-top: 8px; overflow: hidden; }
  .fill { height: 100%; background: linear-gradient(90deg, #667eea, #764ba2); }
  .cov { font-size: 12px; color: #777; margin-top: 3px; }
</style>
</head>
<body>
<div class="wrap">
  <div class="card">
    <h2 style="margin-top:0; color:#333;">Нейро-переводчик</h2>
    <input type="text" id="word" placeholder="Введите слово или фразу..." onkeypress="if(event.key==='Enter') doTranslate()">
    <button onclick="doTranslate()">Перевести</button>
    <div class="result" id="result"></div>
  </div>
</div>
<script>
  function esc(s) {
    return String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');
  }
  async function doTranslate() {
    const w = document.getElementById('word').value;
    if (!w.trim()) return;
    const res = document.getElementById('result');
    res.className = 'result show';
    res.innerHTML = 'Думаю...';
    try {
      const r = await fetch('/api/translate', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({word: w})
      });
      if (!r.ok) throw new Error('Ошибка сервера: ' + r.status);
      const d = await r.json();
      let html = `<div class="word">${esc(d.translation)}</div>`;
      if (d.variants && d.variants.length > 1) {
        html += '<div class="variants">';
        d.variants.forEach(v => {
          html += `<div class="variant"><b>${esc(v.vel)}</b> — ${esc(v.src)} <span class="conf">${Math.round((v.conf||0)*100)}%</span></div>`;
        });
        html += '</div>';
      }
      if (d.details && d.details.length > 1) {
        html += '<div class="details">';
        d.details.forEach(x => {
          html += `<div class="row">${esc(x.ru)} → <span class="${(x.conf||0)>0?'ok':'bad'}">${esc(x.vel)}</span> <span class="src">${esc(x.src)}</span></div>`;
        });
        html += '</div>';
        const cov = Math.round((d.coverage || 0) * 100);
        html += `<div class="bar"><div class="fill" style="width:${cov}%"></div></div><div class="cov">Покрытие словами: ${cov}%</div>`;
      }
      if (d.warning) html += `<div class="warning">⚠️ ${esc(d.warning)}</div>`;
      html += `<div class="source">Источник: ${esc(d.source)}</div>`;
      res.innerHTML = html;
    } catch (err) {
      res.innerHTML = `<div style="color:red;font-weight:bold;">Сбой: ${esc(err.message)}</div>`;
    }
  }
</script>
</body>
</html>
"""

# ─────────────────────────── БАЗА ЗНАНИЙ ───────────────────────────
CORPUS_BLOCKS = []
SENT_PAIRS = []             # [(ru_предложение, vel_предложение, похожесть)]
PHRASES = {}                # нормализованная ru-фраза → оригинальный vel
PHRASES_LIST = []
T_WORD = {}                 # ru слово → {vel слово: ожидаемая вероятность}
T_STEM = {}                 # ru стем  → {vel слово: ожидаемая вероятность}
T_PIVOT = {}                # ru слово → {vel слово: вероятность через английский}
T_PIVOT_STEM = {}
ALIGN_COUNTS = defaultdict(Counter)   # ru стем → счётчики vel слов (из выравнивания)
RU_STEMS_END = defaultdict(Counter)   # (ru стем, vel стем) → счётчик vel окончаний
CONTEXT = defaultdict(Counter)        # ru слово → счётчик (левое, правое, vel)
NGRAMS = defaultdict(Counter)         # ru n-грамма (кортеж) → счётчик vel фраз
NGRAM_KEYS = defaultdict(list)        # длина n → список известных ключей


def _norm_ru(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s]", " ", text.lower())).strip()


def _norm_vel(text: str) -> str:
    text = text.replace("—", " ").replace("–", " ").replace("-", " ")
    text = re.sub(r"[^\w\s'’]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def tokenize_ru(s: str):
    return _norm_ru(s).split()


def tokenize_vel(s: str):
    return _norm_vel(s).lower().split()


def stem_ru(w: str) -> str:
    return w[:RU_STEM_LEN] if len(w) > RU_STEM_LEN else w


def stem_vel(w: str) -> str:
    return w[:RU_STEM_LEN] if len(w) > RU_STEM_LEN else w


def parse_corpus_text(text):
    blocks = []
    positions = [(m.group(1), m.start(), m.end())
                 for m in re.finditer(r"^\s*(\d+)\)\s*$", text, re.MULTILINE)]
    for idx, (_num, _start, body_start) in enumerate(positions):
        body_end = positions[idx + 1][1] if idx + 1 < len(positions) else len(text)
        body = text[body_start:body_end]
        block = {"ru": "", "vel": "", "eng": ""}
        for line in body.splitlines():
            m = re.match(r"^\s*(ru|vel|engl|eng|en)\s*:\s*(.*)$", line, re.IGNORECASE)
            if not m:
                continue
            key = m.group(1).lower()
            if key in ("engl", "eng", "en"):
                key = "eng"
            block[key] = m.group(2).strip()
        if block["ru"] and block["vel"]:
            blocks.append(block)
    return blocks


def split_sents(text):
    parts = SENT_SPLIT_RE.split(text)
    parts = [re.sub(r"^[—–\-\s]+", "", p).strip() for p in parts]
    return [p for p in parts if p]


def sent_sim(a: str, b: str) -> float:
    at, bt = tokenize_ru(a), tokenize_vel(b)
    if not at or not bt:
        return 0.0
    r_char = SequenceMatcher(None, _norm_ru(a), _norm_vel(b).lower()).ratio()
    r_tok = min(len(at), len(bt)) / max(len(at), len(bt))
    return 0.5 * r_char + 0.5 * r_tok


def align_sentences(ru_sents, vel_sents):
    """Монотонное выравнивание предложений через ДП (можно пропускать лишние)."""
    n, m = len(ru_sents), len(vel_sents)
    if n == 0 or m == 0:
        return []
    if n == m:
        return list(zip(ru_sents, vel_sents))
    if n * m > 400:
        return [(ru_sents[0], " ".join(vel_sents))] if n == 1 or m == 1 else []

    NEG = float("-inf")
    dp = [[NEG] * (m + 1) for _ in range(n + 1)]
    par = [[None] * (m + 1) for _ in range(n + 1)]
    dp[0][0] = 0.0
    sm = [[sent_sim(ru_sents[i], vel_sents[j]) for j in range(m)] for i in range(n)]

    for i in range(n + 1):
        for j in range(m + 1):
            cur = dp[i][j]
            if cur == NEG:
                continue
            if i < n and cur > dp[i + 1][j]:
                dp[i + 1][j] = cur
                par[i + 1][j] = ("skip_ru", i, j)
            if j < m and cur - 0.15 > dp[i][j + 1]:
                dp[i][j + 1] = cur - 0.15
                par[i][j + 1] = ("skip_vel", i, j)
            if i < n and j < m and cur + sm[i][j] - 0.3 > dp[i + 1][j + 1]:
                dp[i + 1][j + 1] = cur + sm[i][j] - 0.3
                par[i + 1][j + 1] = ("pair", i, j)

    pairs, i, j = [], n, m
    while i > 0 or j > 0:
        if par[i][j] is None:
            break
        act, pi, pj = par[i][j]
        if act == "pair":
            pairs.append((ru_sents[pi], vel_sents[pj]))
        i, j = pi, pj
    pairs.reverse()
    return pairs if pairs else [( " ".join(ru_sents), " ".join(vel_sents))]


def train_ibm1(bi_sents, iters=10):
    """IBM Model 1: вероятности переводов слово-в-слово методом EM."""
    cooc = defaultdict(Counter)
    for rt, vt in bi_sents:
        ru_u, vel_u = set(rt), set(vt)
        for r in ru_u:
            cooc[r].update(vel_u)
    t = {}
    for r, c in cooc.items():
        s = sum(c.values())
        t[r] = {v: cnt / s for v, cnt in c.items()}
    for _ in range(iters):
        counts = defaultdict(Counter)
        tot = defaultdict(float)
        for rt, vt in bi_sents:
            vel_u, ru_u = set(vt), set(rt)
            for r in ru_u:
                tr = t.get(r)
                if not tr:
                    continue
                z = sum(tr.get(v, 0.0) for v in vel_u)
                if z <= 0:
                    continue
                for v in vel_u:
                    e = tr.get(v, 0.0) / z
                    counts[r][v] += e
                    tot[r] += e
        newt = {}
        for r, c in counts.items():
            if tot[r] > 0:
                newt[r] = {v: cnt / tot[r] for v, cnt in c.items()}
        t = newt
    return t


def _p(r: str, v: str) -> float:
    """Вероятность пары (ru, vel) по обеим моделям."""
    pw = T_WORD.get(r, {}).get(v, 0.0)
    ps = T_STEM.get(stem_ru(r), {}).get(v, 0.0)
    return max(pw, ps)


def align_words(rt, vt, min_p=0.04):
    """Жадное выравнивание слов: для каждого ru-слова — лучший vel-кандидат.
    При равных вероятностях предпочтение отдаётся совпадению позиции."""
    aligns = []
    n, m = len(rt), len(vt)
    for i, r in enumerate(rt):
        best_j, best_p = None, min_p
        for j, v in enumerate(vt):
            p = _p(r, v) + 0.005 * (1.0 - abs(i / n - j / m))
            if p > best_p:
                best_p, best_j = p, j
        if best_j is not None:
            aligns.append((i, best_j, best_p))
    return aligns


def _fetch_text():
    for url in CORPUS_URLS:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            t = urllib.request.urlopen(req, timeout=20).read().decode("utf-8", "replace")
            with open(CACHE_FILE, "w", encoding="utf-8") as f:
                f.write(t)
            return t
        except Exception as e:
            print("Не удалось скачать", url, "—", e)
    if os.path.exists(CACHE_FILE):
        print("Использую локальный кэш корпуса:", CACHE_FILE)
        with open(CACHE_FILE, encoding="utf-8") as f:
            return f.read()
    return ""


def load_corpus():
    global CORPUS_BLOCKS, SENT_PAIRS, PHRASES, PHRASES_LIST, T_WORD, T_STEM, \
        T_PIVOT, T_PIVOT_STEM, ALIGN_COUNTS, RU_STEMS_END, CONTEXT, NGRAMS, NGRAM_KEYS

    CORPUS_BLOCKS, SENT_PAIRS = [], []
    PHRASES, PHRASES_LIST = {}, []
    ALIGN_COUNTS, RU_STEMS_END, CONTEXT = defaultdict(Counter), defaultdict(Counter), defaultdict(Counter)
    NGRAMS, NGRAM_KEYS = defaultdict(Counter), defaultdict(list)

    text = _fetch_text()
    if not text:
        return 0, 0
    CORPUS_BLOCKS = parse_corpus_text(text)

    # 1. Фразы и выровненные предложения
    for b in CORPUS_BLOCKS:
        ru_s, vel_s, eng_s = split_sents(b["ru"]), split_sents(b["vel"]), split_sents(b.get("eng", ""))
        for rs, vs in align_sentences(ru_s, vel_s):
            rn = _norm_ru(rs)
            if rn and vs.strip():
                SENT_PAIRS.append((rs, vs, sent_sim(rs, vs)))
                PHRASES[rn] = vs.strip()
                PHRASES_LIST.append(rn)
        rn = _norm_ru(b["ru"])
        if rn and b["vel"].strip():
            PHRASES.setdefault(rn, b["vel"].strip())
            PHRASES_LIST.append(rn)

    # 2. Токены для моделей
    bi_word, bi_stem, bi_ru_eng, bi_eng_vel = [], [], [], []
    for rs, vs, sim in SENT_PAIRS:
        rt, vt = tokenize_ru(rs), tokenize_vel(vs)
        if not rt or not vt:
            continue
        if sim >= 0.2:
            bi_word.append((rt, vt))
            bi_stem.append(([stem_ru(w) for w in rt], vt))

    for b in CORPUS_BLOCKS:
        if not b.get("eng"):
            continue
        ru_s, eng_s, vel_s = split_sents(b["ru"]), split_sents(b["eng"]), split_sents(b["vel"])
        for rs, es in align_sentences(ru_s, eng_s):
            rt, et = tokenize_ru(rs), tokenize_ru(es)
            if rt and et:
                bi_ru_eng.append((rt, et))
        for es, vs in align_sentences(eng_s, vel_s):
            et, vt = tokenize_ru(es), tokenize_vel(vs)
            if et and vt:
                bi_eng_vel.append((et, vt))

    # 3. Обучение моделей
    T_WORD = train_ibm1(bi_word, iters=10)
    T_STEM = train_ibm1(bi_stem, iters=10)

    T_RU_ENG = train_ibm1(bi_ru_eng, iters=8)
    T_ENG_VEL = train_ibm1(bi_eng_vel, iters=8)
    T_PIVOT, T_PIVOT_STEM = {}, {}
    for r, dist_e in T_RU_ENG.items():
        agg = Counter()
        for e, pe in dist_e.items():
            for v, pv in T_ENG_VEL.get(e, {}).items():
                agg[v] += pe * pv
        if agg:
            T_PIVOT[r] = agg
            T_PIVOT_STEM.setdefault(stem_ru(r), Counter()).update(agg)

    # 4. Выравнивание → статистика контекста, окончаний и n-грамм
    for rt, vt in bi_word:
        al = align_words(rt, vt)
        by_i = {i: j for i, j, _ in al}
        for i, j, _p_ in al:
            r, v = rt[i], vt[j]
            ALIGN_COUNTS[stem_ru(r)][v] += 1
            vs_ = stem_vel(v)
            if len(v) > len(vs_):
                RU_STEMS_END[(stem_ru(r), vs_)][v[len(vs_):]] += 1
            left = rt[i - 1] if i > 0 else ""
            right = rt[i + 1] if i + 1 < len(rt) else ""
            CONTEXT[r][(left, right, v)] += 1
        for n in (2, 3, 4):
            for k in range(0, len(rt) - n + 1):
                if any(i not in by_i for i in range(k, k + n)):
                    continue
                js = [by_i[i] for i in range(k, k + n)]
                if all(js[t] < js[t + 1] for t in range(len(js) - 1)):
                    NGRAMS[tuple(rt[k:k + n])][" ".join(vt[by_i[i]] for i in range(k, k + n))] += 1

    for key in NGRAMS:
        NGRAM_KEYS[len(key)].append(key)

    print(f"Корпус: блоков {len(CORPUS_BLOCKS)}, предложений {len(SENT_PAIRS)}, "
          f"ru-слов {len(T_WORD)}, ru-стемов {len(T_STEM)}")
    return 1, len(CORPUS_BLOCKS)


try:
    load_corpus()
except Exception as e:
    print(f"Критическая ошибка при старте load_corpus: {e}")


# ─────────────────────────── ПЕРЕВОДЧИК ───────────────────────────
_DICT_CACHE = None


def _get_dict():
    global _DICT_CACHE
    if _DICT_CACHE is None:
        _DICT_CACHE = {}
        try:
            from dictionary import DICTIONARY
            for k, v in DICTIONARY.items():
                clean_k = re.sub(r"[^\w\s]", " ", k.lower()).strip()
                if isinstance(v, dict):
                    _DICT_CACHE[clean_k] = v.get("translation", str(v))
                else:
                    _DICT_CACHE[clean_k] = str(v)
        except Exception as e:
            print(f"ОШИБКА ЗАГРУЗКИ DICTIONARY: {e}")
    return _DICT_CACHE


def _dict_lookup(word: str):
    d = _get_dict()
    return d.get(word.lower())


def _try_morphology(word: str):
    s = stem_ru(word)
    cands = ALIGN_COUNTS.get(s) or ALIGN_COUNTS.get(word)
    if not cands:
        return None
    best_v = cands.most_common(1)[0][0]
    vs_ = stem_vel(best_v)
    key = (s, vs_)
    if key in RU_STEMS_END and RU_STEMS_END[key]:
        end = RU_STEMS_END[key].most_common(1)[0][0]
        if end:
            return vs_ + end
    return best_v


def word_candidates(w: str):
    """Список вариантов (vel, вероятность, источник) для одного слова."""
    out = []
    d = _dict_lookup(w)
    if d:
        return [(d, 1.0, "словарь")]
    if w in T_WORD and T_WORD[w]:
        c = T_WORD[w]
        tot = sum(c.values())
        for v, cnt in sorted(c.items(), key=lambda x: -x[1])[:5]:
            out.append((v, cnt / tot, "модель корпуса"))
        return out
    s = stem_ru(w)
    if s in T_STEM and T_STEM[s]:
        c = T_STEM[s]
        tot = sum(c.values())
        for v, cnt in sorted(c.items(), key=lambda x: -x[1])[:5]:
            out.append((v, cnt / tot, "стем-модель корпуса"))
        return out
    if w in T_PIVOT and T_PIVOT[w]:
        c = T_PIVOT[w]
        tot = sum(c.values())
        for v, cnt in sorted(c.items(), key=lambda x: -x[1])[:3]:
            out.append((v, 0.6 * cnt / tot, "через английский (пивот)"))
        return out
    ps = T_PIVOT_STEM.get(s)
    if ps:
        tot = sum(ps.values())
        for v, cnt in ps.most_common(3):
            out.append((v, 0.5 * cnt / tot, "через английский (пивот, стем)"))
        return out
    m = _try_morphology(w)
    if m:
        return [(m, 0.3, "морфология (корень + окончание)")]
    if w in CONTEXT and CONTEXT[w]:
        triples = CONTEXT[w].most_common(1)[0][0]
        return [(triples[2], 0.2, "контекст предложения")]
    return []


def closest_known_word(w: str):
    best, bs = None, 0.0
    for known in T_WORD:
        s = SequenceMatcher(None, w, known).ratio()
        if s > bs:
            bs, best = s, known
    return best, bs


def best_phrase_match(words):
    q_str = " ".join(words)
    q_set = set(words)
    best_key, best_score = None, 0.0
    for ph in PHRASES_LIST:
        pt = ph.split()
        r1 = SequenceMatcher(None, q_str, ph).ratio()
        r2 = len(q_set & set(pt)) / max(len(set(pt)), len(q_set), 1)
        s = 0.5 * r1 + 0.5 * r2
        if s > best_score:
            best_score, best_key = s, ph
    return best_key, best_score


def ngram_lookup(key):
    if key in NGRAMS:
        return NGRAMS[key].most_common(1)[0][0], 1.0, "точная n-грамма"
    key_str = " ".join(key)
    best, bs = None, 0.0
    for cand in NGRAM_KEYS.get(len(key), []):
        s = SequenceMatcher(None, key_str, " ".join(cand)).ratio()
        if s > bs:
            bs, best = s, cand
    if best and bs >= 0.65:
        return NGRAMS[best].most_common(1)[0][0], bs, "нечёткая n-грамма"
    return None


def translate_logic(query):
    raw = query.strip()
    if not raw:
        return {"translation": "", "source": ""}
    q_clean = _norm_ru(raw)
    if not q_clean:
        return {"translation": raw, "source": "Нет букв"}
    words = q_clean.split()

    # ── 1. Точная фраза ──
    if q_clean in PHRASES:
        return {"translation": PHRASES[q_clean], "source": "База текстов (точная фраза)"}

    # ── 2. Нечёткий поиск фразы ──
    if len(words) >= 2:
        key, score = best_phrase_match(words)
        if key and score >= 0.4:
            warning = None
            if score < 0.6:
                warning = "Совпадение слабое — перевод может быть неточным."
            elif score < 0.85:
                warning = "Найдено частичное совпадение."
            return {
                "translation": PHRASES[key],
                "source": f"Нечёткий поиск фраз (совпадение {int(score * 100)}%)",
                "warning": warning,
            }

    # ── 3. Одно слово ──
    if len(words) == 1:
        w = words[0]
        cands = word_candidates(w)
        if not cands:
            near, ns = closest_known_word(w)
            if near and ns >= 0.75:
                cands = word_candidates(near)
                if cands:
                    return {
                        "translation": cands[0][0],
                        "variants": [{"vel": v, "conf": p, "src": s} for v, p, s in cands],
                        "source": f"Похожее слово «{near}» ({int(ns * 100)}%)",
                        "warning": f"Точного слова «{w}» нет в корпусе, взято похожее «{near}».",
                    }
            return {"translation": "Не найдено", "source": "Нет данных"}
        return {
            "translation": cands[0][0],
            "variants": [{"vel": v, "conf": p, "src": s} for v, p, s in cands],
            "source": cands[0][2],
        }

    # ── 4. Пословный перевод с n-граммами ──
    result_tokens, details = [], []
    i, n_words = 0, len(words)
    used_ng = False
    while i < n_words:
        matched = False
        for size in (4, 3, 2):
            if i + size > n_words:
                continue
            key = tuple(words[i:i + size])
            hit = ngram_lookup(key)
            if hit:
                vel, conf, src = hit
                result_tokens.append(vel)
                details.append({"ru": " ".join(key), "vel": vel, "src": src, "conf": conf})
                i += size
                matched = True
                used_ng = True
                break
        if matched:
            continue
        w = words[i]
        cands = word_candidates(w)
        if cands:
            v, p, src = cands[0]
            result_tokens.append(v)
            details.append({"ru": w, "vel": v, "src": src, "conf": p})
        else:
            result_tokens.append(w)
            details.append({"ru": w, "vel": w, "src": "не найдено", "conf": 0})
        i += 1

    translated = sum(1 for d_ in details if d_["conf"] > 0)
    coverage = translated / len(details) if details else 0.0
    if used_ng:
        source = "Смешанный анализ (n-граммы + вероятностная модель)"
    else:
        source = "Смешанный анализ (модель корпуса EM + словарь)"
    warning = None
    if coverage < 0.5:
        warning = f"Переведено только {int(coverage * 100)}% слов — для остальных нет данных в корпусе."
    return {
        "translation": " ".join(result_tokens),
        "source": source,
        "details": details,
        "coverage": coverage,
        "warning": warning,
    }


@app.route("/")
def index():
    return render_template_string(HTML)


@app.route("/api/translate", methods=["POST"])
def translate():
    data = request.get_json(silent=True) or {}
    return jsonify(translate_logic(data.get("word", "")))


@app.route("/api/reload", methods=["POST"])
def reload_corpus():
    sources, blocks = load_corpus()
    return jsonify({
        "status": "ok",
        "sources": sources,
        "blocks": blocks,
        "sentences": len(SENT_PAIRS),
        "ru_words": len(T_WORD),
        "ru_stems": len(T_STEM),
        "pivot_words": len(T_PIVOT),
    })


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))
