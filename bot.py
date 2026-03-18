"""
Telegram Quiz Bot — опитувальник з навчального матеріалу
Використовує Claude AI для генерації питань
"""

import os
import json
import logging
import asyncio
from dotenv import load_dotenv
from anthropic import Anthropic

load_dotenv()
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application, CommandHandler, MessageHandler,
    CallbackQueryHandler, ContextTypes, filters, ConversationHandler
)

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO
)
logger = logging.getLogger(__name__)

TELEGRAM_TOKEN = os.getenv("TELEGRAM_TOKEN", "YOUR_TELEGRAM_BOT_TOKEN")
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "YOUR_ANTHROPIC_API_KEY")

client = Anthropic(api_key=ANTHROPIC_API_KEY)

# Стани розмови
WAITING_MATERIAL = 1
WAITING_SETTINGS = 2
IN_QUIZ = 3
WAITING_OPEN_ANSWER = 4

# Типи питань
Q_TYPES = {
    "mixed": "Всі типи",
    "multiple_choice": "Вибір відповіді",
    "true_false": "Правда/Неправда",
    "open": "Відкриті питання",
}


def get_user_data(context: ContextTypes.DEFAULT_TYPE) -> dict:
    """Отримати або ініціалізувати дані користувача."""
    if "quiz" not in context.user_data:
        context.user_data["quiz"] = {
            "material": "",
            "questions": [],
            "current_q": 0,
            "score": 0,
            "results": [],
            "q_type": "mixed",
            "q_count": 5,
        }
    return context.user_data["quiz"]


async def generate_questions(material: str, q_type: str, q_count: int) -> list:
    """Генерувати питання через Claude API."""
    type_instruction = {
        "mixed": "Mix question types: use multiple_choice (4 options), true_false, and open questions.",
        "multiple_choice": "Use ONLY multiple_choice questions (4 options, 1 correct).",
        "true_false": "Use ONLY true_false questions (options: ['Правда', 'Неправда']).",
        "open": "Use ONLY open questions (no options).",
    }.get(q_type, "Mix all types.")

    prompt = f"""You are a quiz generator. Based on the educational material, generate exactly {q_count} questions in Ukrainian.
{type_instruction}

Return ONLY valid JSON (no markdown, no explanation):
{{"questions": [{{"id": 1, "type": "multiple_choice|true_false|open", "question": "...", "options": ["A","B","C","D"], "correct": "exact correct option text", "explanation": "brief explanation"}}]}}

For open questions set options to [] and correct to a short model answer.
For true_false use options: ["Правда", "Неправда"].

MATERIAL:
{material[:4000]}"""

    response = client.messages.create(
        model="claude-sonnet-4-20250514",
        max_tokens=2000,
        messages=[{"role": "user", "content": prompt}]
    )

    text = response.content[0].text.strip()
    text = text.replace("```json", "").replace("```", "").strip()
    data = json.loads(text)
    return data["questions"]


async def check_open_answer(question: str, correct: str, user_answer: str) -> tuple[bool, str]:
    """Перевірити відкриту відповідь через Claude."""
    prompt = f"""Evaluate this quiz answer briefly. Return JSON only:
{{"correct": true/false, "feedback": "1-2 sentence feedback in Ukrainian"}}

Question: {question}
Model answer: {correct}
User answer: {user_answer}"""

    response = client.messages.create(
        model="claude-sonnet-4-20250514",
        max_tokens=200,
        messages=[{"role": "user", "content": prompt}]
    )
    text = response.content[0].text.strip().replace("```json", "").replace("```", "").strip()
    data = json.loads(text)
    return data["correct"], data["feedback"]


# ─── Команди ───────────────────────────────────────────────────────────────

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Команда /start."""
    context.user_data.clear()
    await update.message.reply_text(
        "👋 Привіт! Я бот-опитувальник.\n\n"
        "Надішли мені навчальний матеріал (текст лекції, параграфа або теми), "
        "і я згенерую питання для перевірки знань.\n\n"
        "📝 Надішли текст матеріалу, щоб почати:"
    )
    return WAITING_MATERIAL


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Команда /help."""
    await update.message.reply_text(
        "📚 *Як користуватись ботом:*\n\n"
        "1. /start — почати новий сеанс\n"
        "2. Надіслати текст навчального матеріалу\n"
        "3. Обрати налаштування (тип питань, кількість)\n"
        "4. Відповідати на питання\n"
        "5. Отримати результат\n\n"
        "Команди під час опитування:\n"
        "/skip — пропустити питання\n"
        "/result — завершити та показати результат\n"
        "/restart — почати знову з тим самим матеріалом",
        parse_mode="Markdown"
    )


async def receive_material(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Отримати навчальний матеріал."""
    data = get_user_data(context)
    data["material"] = update.message.text

    keyboard = [
        [
            InlineKeyboardButton("🎲 Всі типи", callback_data="type_mixed"),
            InlineKeyboardButton("🔘 Вибір", callback_data="type_multiple_choice"),
        ],
        [
            InlineKeyboardButton("✅ Правда/Неправда", callback_data="type_true_false"),
            InlineKeyboardButton("✏️ Відкриті", callback_data="type_open"),
        ],
        [
            InlineKeyboardButton("5 питань ✓", callback_data="count_5"),
            InlineKeyboardButton("10 питань", callback_data="count_10"),
            InlineKeyboardButton("15 питань", callback_data="count_15"),
        ],
        [InlineKeyboardButton("▶️ Почати опитування", callback_data="start_quiz")],
    ]

    await update.message.reply_text(
        f"✅ Матеріал отримано ({len(data['material'])} символів)\n\n"
        "⚙️ *Налаштування:*\n"
        "Оберіть тип питань і кількість, потім натисніть «Почати»:",
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode="Markdown"
    )
    return WAITING_SETTINGS


async def settings_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Обробити вибір налаштувань."""
    query = update.callback_query
    await query.answer()
    data = get_user_data(context)
    action = query.data

    if action.startswith("type_"):
        data["q_type"] = action[5:]
    elif action.startswith("count_"):
        data["q_count"] = int(action[6:])
    elif action == "start_quiz":
        await query.edit_message_text("⏳ Генерую питання, зачекайте...")
        try:
            data["questions"] = await generate_questions(
                data["material"], data["q_type"], data["q_count"]
            )
            data["current_q"] = 0
            data["score"] = 0
            data["results"] = []
            await query.message.reply_text(
                f"🎯 Готово! Згенеровано {len(data['questions'])} питань.\n"
                f"Тип: {Q_TYPES.get(data['q_type'], data['q_type'])}\n\n"
                "Починаємо! 🚀"
            )
            return await send_question(query.message, context)
        except Exception as e:
            logger.error(f"Error generating questions: {e}")
            await query.message.reply_text(
                "❌ Помилка генерації питань. Перевірте матеріал і спробуйте /start"
            )
            return WAITING_MATERIAL

    # Оновити кнопки з поточними налаштуваннями
    q_type = data.get("q_type", "mixed")
    q_count = data.get("q_count", 5)

    type_labels = {
        "mixed": "🎲 Всі типи ✓",
        "multiple_choice": "🔘 Вибір ✓",
        "true_false": "✅ Правда/Неправда ✓",
        "open": "✏️ Відкриті ✓",
    }
    count_labels = {5: "5 питань ✓", 10: "10 питань ✓", 15: "15 питань ✓"}

    keyboard = [
        [
            InlineKeyboardButton(
                type_labels.get("mixed", "🎲 Всі типи") if q_type == "mixed" else "🎲 Всі типи",
                callback_data="type_mixed"
            ),
            InlineKeyboardButton(
                type_labels.get("multiple_choice", "🔘 Вибір") if q_type == "multiple_choice" else "🔘 Вибір",
                callback_data="type_multiple_choice"
            ),
        ],
        [
            InlineKeyboardButton(
                type_labels.get("true_false", "✅ Правда/Неправда") if q_type == "true_false" else "✅ Правда/Неправда",
                callback_data="type_true_false"
            ),
            InlineKeyboardButton(
                type_labels.get("open", "✏️ Відкриті") if q_type == "open" else "✏️ Відкриті",
                callback_data="type_open"
            ),
        ],
        [
            InlineKeyboardButton(count_labels.get(5, "5 питань") if q_count == 5 else "5 питань", callback_data="count_5"),
            InlineKeyboardButton(count_labels.get(10, "10 питань") if q_count == 10 else "10 питань", callback_data="count_10"),
            InlineKeyboardButton(count_labels.get(15, "15 питань") if q_count == 15 else "15 питань", callback_data="count_15"),
        ],
        [InlineKeyboardButton("▶️ Почати опитування", callback_data="start_quiz")],
    ]

    await query.edit_message_reply_markup(reply_markup=InlineKeyboardMarkup(keyboard))
    return WAITING_SETTINGS


async def send_question(message, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Надіслати поточне питання."""
    data = get_user_data(context)
    idx = data["current_q"]
    questions = data["questions"]

    if idx >= len(questions):
        return await show_results(message, context)

    q = questions[idx]
    progress = f"[{idx + 1}/{len(questions)}]"
    q_type_emoji = {"multiple_choice": "🔘", "true_false": "✅", "open": "✏️"}.get(q["type"], "❓")

    header = f"{q_type_emoji} *Питання {idx + 1} з {len(questions)}*\n\n"
    question_text = f"{header}{q['question']}"

    if q["type"] == "open":
        await message.reply_text(
            question_text + "\n\n_Напишіть вашу відповідь:_",
            parse_mode="Markdown"
        )
        return WAITING_OPEN_ANSWER
    else:
        keyboard = [
            [InlineKeyboardButton(opt, callback_data=f"answer_{i}")]
            for i, opt in enumerate(q["options"])
        ]
        await message.reply_text(
            question_text,
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode="Markdown"
        )
        return IN_QUIZ


async def answer_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Обробити відповідь на питання з варіантами."""
    query = update.callback_query
    await query.answer()
    data = get_user_data(context)
    idx = data["current_q"]
    q = data["questions"][idx]

    chosen_idx = int(query.data.split("_")[1])
    chosen = q["options"][chosen_idx]
    is_correct = chosen == q["correct"]

    if is_correct:
        data["score"] += 1
        feedback = f"✅ *Правильно!*\n\n_{q.get('explanation', '')}_ "
    else:
        feedback = f"❌ *Неправильно.*\nПравильна відповідь: *{q['correct']}*\n\n_{q.get('explanation', '')}_"

    data["results"].append({
        "question": q["question"],
        "your_answer": chosen,
        "correct": q["correct"],
        "ok": is_correct,
    })

    await query.edit_message_reply_markup(reply_markup=None)
    await query.message.reply_text(feedback, parse_mode="Markdown")

    data["current_q"] += 1
    await asyncio.sleep(0.5)
    return await send_question(query.message, context)


async def receive_open_answer(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Обробити відкриту відповідь."""
    data = get_user_data(context)
    idx = data["current_q"]
    q = data["questions"][idx]
    user_answer = update.message.text

    await update.message.reply_text("🔍 Перевіряю відповідь...")

    try:
        is_correct, feedback_text = await check_open_answer(
            q["question"], q["correct"], user_answer
        )
    except Exception:
        keywords = q["correct"].lower().split()
        matches = sum(1 for kw in keywords if len(kw) > 3 and kw in user_answer.lower())
        is_correct = matches >= max(1, len(keywords) // 3)
        feedback_text = f"Правильна відповідь: {q['correct']}"

    if is_correct:
        data["score"] += 1
        reply = f"✅ *Добра відповідь!*\n\n{feedback_text}"
    else:
        reply = f"❌ *Не зовсім точно.*\n\n{feedback_text}"

    data["results"].append({
        "question": q["question"],
        "your_answer": user_answer,
        "correct": q["correct"],
        "ok": is_correct,
    })

    await update.message.reply_text(reply, parse_mode="Markdown")
    data["current_q"] += 1
    await asyncio.sleep(0.5)
    return await send_question(update.message, context)


async def show_results(message, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Показати фінальні результати."""
    data = get_user_data(context)
    score = data["score"]
    total = len(data["questions"])
    pct = round(score / total * 100) if total else 0

    if pct >= 80:
        emoji, verdict = "🎉", "Відмінно! Матеріал засвоєно добре."
    elif pct >= 60:
        emoji, verdict = "👍", "Непогано! Варто повторити деякі теми."
    else:
        emoji, verdict = "📚", "Рекомендуємо повторити матеріал."

    summary = f"{emoji} *Результат: {score}/{total} ({pct}%)*\n_{verdict}_\n\n"
    summary += "📋 *Детально:*\n"
    for i, r in enumerate(data["results"], 1):
        mark = "✅" if r["ok"] else "❌"
        summary += f"{mark} {i}. {r['question'][:60]}...\n" if len(r["question"]) > 60 else f"{mark} {i}. {r['question']}\n"

    keyboard = [[
        InlineKeyboardButton("🔄 Пройти знову", callback_data="restart"),
        InlineKeyboardButton("📝 Новий матеріал", callback_data="new_material"),
    ]]

    await message.reply_text(
        summary,
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode="Markdown"
    )
    return ConversationHandler.END


async def result_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Обробити кнопки після результату."""
    query = update.callback_query
    await query.answer()

    if query.data == "restart":
        data = get_user_data(context)
        data["current_q"] = 0
        data["score"] = 0
        data["results"] = []
        await query.message.reply_text("🔄 Починаємо знову!")
        return await send_question(query.message, context)
    elif query.data == "new_material":
        context.user_data.clear()
        await query.message.reply_text("📝 Надішли новий навчальний матеріал:")
        return WAITING_MATERIAL


async def skip_question(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Пропустити питання /skip."""
    data = get_user_data(context)
    if not data["questions"] or data["current_q"] >= len(data["questions"]):
        await update.message.reply_text("Немає активного питання.")
        return IN_QUIZ

    q = data["questions"][data["current_q"]]
    data["results"].append({
        "question": q["question"],
        "your_answer": "— пропущено —",
        "correct": q["correct"],
        "ok": False,
    })
    data["current_q"] += 1
    await update.message.reply_text("⏭ Питання пропущено.")
    return await send_question(update.message, context)


async def finish_quiz(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Завершити опитування /result."""
    return await show_results(update.message, context)


async def restart_quiz(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Перезапустити з тим самим матеріалом /restart."""
    data = get_user_data(context)
    if not data.get("questions"):
        await update.message.reply_text("Немає активного матеріалу. Надішли /start")
        return WAITING_MATERIAL

    data["current_q"] = 0
    data["score"] = 0
    data["results"] = []
    await update.message.reply_text("🔄 Починаємо знову!")
    return await send_question(update.message, context)


async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Скасувати /cancel."""
    context.user_data.clear()
    await update.message.reply_text("Сеанс скасовано. Натисни /start щоб почати знову.")
    return ConversationHandler.END


def main() -> None:
    app = Application.builder().token(TELEGRAM_TOKEN).build()

    conv_handler = ConversationHandler(
        entry_points=[CommandHandler("start", start)],
        states={
            WAITING_MATERIAL: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, receive_material)
            ],
            WAITING_SETTINGS: [
                CallbackQueryHandler(settings_callback)
            ],
            IN_QUIZ: [
                CallbackQueryHandler(answer_callback, pattern=r"^answer_"),
                CallbackQueryHandler(result_callback, pattern=r"^(restart|new_material)$"),
                CommandHandler("skip", skip_question),
                CommandHandler("result", finish_quiz),
                CommandHandler("restart", restart_quiz),
            ],
            WAITING_OPEN_ANSWER: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, receive_open_answer),
                CommandHandler("skip", skip_question),
                CommandHandler("result", finish_quiz),
            ],
        },
        fallbacks=[CommandHandler("cancel", cancel)],
        allow_reentry=True,
    )

    app.add_handler(conv_handler)
    app.add_handler(CommandHandler("help", help_command))

    logger.info("Бот запущено!")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
