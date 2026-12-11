from collections import Counter
import os
import re
from ddgs import DDGS
from flask import Flask, jsonify, render_template, request

# Указываем новую папку для интерфейса: search_ai_ui
app = Flask(__name__, template_folder="search_ai_ui")

# Словарь в памяти: {"слово": [частота, длина, кол-во_соседей]}
word_dict = {}


# 1. Функция поиска в интернете
def search_web(query):
    results = []
    try:
        with DDGS() as ddgs:
            search_res = ddgs.text(query, region="ru-ru", max_results=3)
            for item in search_res:
                title = item.get("title", "")
                body = item.get("body", "")
                results.append(f"{title}. {body}")
    except Exception as e:
        return f"Ошибка поиска: {e}"
    return "\n\n".join(results)


# 2. Функция обучения: разбирает текст на слова и пишет цифры
def learn_from_text(text):
    words = re.findall(r"[а-яА-ЯёЁa-zA-Z]+", text.lower())

    for i, word in enumerate(words):
        next_word_len = len(words[i + 1]) if i + 1 < len(words) else 0

        if word not in word_dict:
            word_dict[word] = [1, len(word), next_word_len]
        else:
            word_dict[word][0] += 1
            word_dict[word][2] = (word_dict[word][2] + next_word_len) // 2


# Главная страница
@app.route("/")
def index():
    return render_template("chat.html")


# Обработка сообщений из чата
@app.route("/ask", methods=["POST"])
def ask():
    user_message = request.json.get("message", "")
    if not user_message:
        return jsonify({"reply": "Напиши хоть что-нибудь!"})

    web_info = search_web(user_message)
    learn_from_text(web_info)
    learn_from_text(user_message)

    sample_words = list(word_dict.items())[-5:]
    dict_preview = "\n".join(
        [f"{w} {codes}" for w, codes in sample_words]
    )

    reply = (
        f"Вот что я нашёл в сети:\n\n{web_info}\n\n"
        f"--- Моя память (всего слов: {len(word_dict)}) ---\n"
        f"{dict_preview}"
    )
    return jsonify({"reply": reply})


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)


