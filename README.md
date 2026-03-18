# 🎓 Telegram Quiz Bot

Telegram-бот для опитування з навчального матеріалу на базі Claude AI.

## Можливості

- 📝 Генерація питань з будь-якого тексту
- 🔘 Вибір відповіді (4 варіанти)
- ✅ Правда / Неправда
- ✏️ Відкриті питання (перевірка через AI)
- 📊 Детальний результат після опитування
- 🔄 Можливість пройти знову

---

## Швидкий старт

### 1. Отримати Telegram токен

1. Відкрий Telegram, знайди [@BotFather](https://t.me/BotFather)
2. Надішли `/newbot`
3. Введи назву і username бота
4. Скопіюй токен (виглядає як `123456789:AABBccdd...`)

### 2. Отримати Anthropic API ключ

1. Зайди на [console.anthropic.com](https://console.anthropic.com)
2. API Keys → Create Key
3. Скопіюй ключ

### 3. Налаштування

```bash
# Клонуй або розпакуй файли бота
cd quiz_bot

# Встанови залежності
pip install -r requirements.txt

# Створи .env файл
cp .env.example .env
# Відредагуй .env і встав свої токени
```

### 4. Запуск

```bash
python bot.py
```

---

## Структура проекту

```
quiz_bot/
├── bot.py            — основний код бота
├── requirements.txt  — залежності
├── .env.example      — шаблон змінних середовища
├── .env              — твої токени (не комітити!)
└── README.md
```

---

## Розгортання на хмарі (Railway)

1. Зареєструйся на [railway.app](https://railway.app)
2. New Project → Deploy from GitHub (або завантаж файли)
3. Додай змінні середовища:
   - `TELEGRAM_TOKEN`
   - `ANTHROPIC_API_KEY`
4. Railway автоматично запустить `python bot.py`

## Розгортання на Render

1. Зареєструйся на [render.com](https://render.com)
2. New → Background Worker
3. Build Command: `pip install -r requirements.txt`
4. Start Command: `python bot.py`
5. Додай Environment Variables

---

## Команди бота

| Команда | Дія |
|---------|-----|
| `/start` | Почати новий сеанс |
| `/help` | Показати довідку |
| `/skip` | Пропустити питання |
| `/result` | Завершити і показати результат |
| `/restart` | Пройти ще раз з тим самим матеріалом |
| `/cancel` | Скасувати поточний сеанс |

---

## Як користуватись

1. `/start` — запустити бота
2. Надіслати текст лекції або параграфа
3. Обрати тип питань і кількість
4. Відповідати на питання
5. Отримати результат з поясненнями
