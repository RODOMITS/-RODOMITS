import asyncio
import logging
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import CommandStart, Command
from aiogram.utils.keyboard import InlineKeyboardBuilder

# Вставь сюда токен своего бота
TOKEN = "8729448682:AAHPm050APFUCbGLsV8eBKNfHgJiNB-gOto"

bot = Bot(token=TOKEN)
dp = Dispatcher()

# Временная база данных в памяти (в продакшене лучше юзать JSON или SQLite)
# Структура: {chat_id: {"channel": "channel_id", "users": set(), "reputation": {user_id: count}}}
db = {}

def init_chat_db(chat_id: int):
    if chat_id not in db:
        db[chat_id] = {"channel": None, "users": set(), "reputation": {}}

# --- РАБОТА В ЛС (Приветствие) ---
@dp.message(F.chat.type == "private", CommandStart())
async def cmd_start(message: types.Message):
    # Кнопка для добавления бота в группу
    builder = InlineKeyboardBuilder()
    bot_username = (await bot.get_me()).username
    builder.row(types.InlineKeyboardButton(
        text="👤 Добавить в группу",
        url=f"https://t.me/{bot_username}?startgroup=true"
    ))
    
    await message.answer(
        "Привет! Я помощник RODOMITSа. Ты можешь добавить меня в группу👇",
        reply_markup=builder.as_markup()
    )

# --- МОНИТОРИНГ ЧАТА (Сбор активных юзеров для пинга) ---
@dp.message(F.chat.type.in_({"group", "supergroup"}))
async def track_activity(message: types.Message):
    chat_id = message.chat.id
    init_chat_db(chat_id)
    
    # Добавляем юзера в список активных (чтобы потом пинговать)
    if not message.from_user.is_bot:
        db[chat_id]["users"].add(message.from_user.id)

    # 1. Проверка подписки на обязательный канал (если он установлен)
    target_channel = db[chat_id]["channel"]
    if target_channel:
        try:
            member = await bot.get_chat_member(chat_id=target_channel, user_id=message.from_user.id)
            # Если статус left, kicked — значит не подписан
            if member.status in ["left", "kicked"]:
                user_mention = message.from_user.mention_html()
                await message.answer(
                    f"{user_mention}, ты не подписан на эти каналы! {target_channel}",
                    parse_mode="HTML"
                )
                return # Прерываем выполнение, если не подписан
        except Exception:
            # Если бот не админ в канале или канал указан неверно
            pass

    # 2. ФИЧА: Система Репутации (ответ на сообщение со знаком + или "спасибо")
    if message.reply_to_message and not message.reply_to_message.from_user.is_bot:
        text = message.text.lower().strip()
        if text in ["+", "спасибо", "респект", "от души"]:
            from_user = message.from_user
            to_user = message.reply_to_message.from_user
            
            if from_user.id == to_user.id:
                await message.reply("Эй, самому себе репутацию крутить нельзя! 😂")
                return
                
            rep = db[chat_id]["reputation"]
            rep[to_user.id] = rep.get(to_user.id, 0) + 1
            
            await message.answer(
                f"🔥 {from_user.mention_html()} поднял репутацию {to_user.mention_html()}!\n"
                f"Теперь у него <b>{rep[to_user.id]}</b> реп.",
                parse_mode="HTML"
            )

    # Вызов команд через текст (Установить канал, Пинг)
    await handle_text_commands(message)

# --- ХЕНДЛЕР ТЕКСТОВЫХ КОМАНД ---
async def handle_text_commands(message: types.Message):
    chat_id = message.chat.id
    text = message.text or ""
    
    # КОМАНДА: Установить канал
    if text.startswith("Установить канал"):
        lines = text.split("\n")
        if len(lines) > 1 and lines[1].strip():
            channel_id = lines[1].strip()
            # Форматируем, если забыли собачку
            if not channel_id.startswith("@") and not channel_id.startswith("-100"):
                channel_id = "@" + channel_id
            
            db[chat_id]["channel"] = channel_id
            await message.reply(f"Теперь все участники должны быть подписаны на {channel_id}! Чтобы отключить напиши Установить канал и пустоту.")
        else:
            db[chat_id]["channel"] = None
            await message.reply("Обязательный канал успешно отключен.")

    # КОМАНДА: Пинг (Общий сбор)
    elif text.lower() == "пинг":
        users_to_ping = db[chat_id]["users"]
        if not users_to_ping:
            await message.reply("Пока никто не писал в чат, некого тегать!")
            return
            
        ping_text = "⚠️ <b>ОБЩИЙ СБОР! ЗАХОДИМ В СЕТЬ!</b> ⚠️\n\n"
        for user_id in list(users_to_ping):
            try:
                member = await bot.get_chat_member(chat_id, user_id)
                if member.status not in ["left", "kicked"]:
                    ping_text += f"<a href='tg://user?id={user_id}'>⚡</a> "
            except Exception:
                continue
                
        await message.answer(ping_text, parse_mode="HTML")

    # ФИЧА: Посмотреть топ репутации чата
    elif text.lower() == "топ реп":
        rep = db[chat_id].get("reputation", {})
        if not rep:
            await message.reply("В этом чате ещё никто не заслужил респект.")
            return
            
        sorted_rep = sorted(rep.items(), key=lambda x: x[1], reverse=True)[:10]
        top_text = "🏆 <b>Топ уважаемых людей чата:</b>\n\n"
        
        for i, (u_id, score) in enumerate(sorted_rep, 1):
            try:
                member = await bot.get_chat_member(chat_id, u_id)
                top_text += f"{i}. {member.user.first_name} — <b>{score}</b>\n"
            except Exception:
                top_text += f"{i}. ID: {u_id} — <b>{score}</b>\n"
                
        await message.answer(top_text, parse_mode="HTML")

# --- ФИЧА: АВТО-ПРИВЕТСТВИЕ НОВЫХ УЧАСТНИКОВ ---
@dp.message(F.new_chat_members)
async def welcome_new_members(message: types.Message):
    chat_id = message.chat.id
    init_chat_db(chat_id)
    
    for member in message.new_chat_members:
        if member.is_bot:
            continue
        db[chat_id]["users"].add(member.id) # Сразу закидываем в базу для пинга
        
        welcome_text = (
            f"Сап, {member.mention_html()}! Добро пожаловать в чат RODOMITSа! 🎬\n"
            f"Располагайся, общайся и не лови баги. "
            f"Напиши '+' в ответ на годную мысль соседа, чтобы накинуть ему репутации!"
        )
        await message.answer(welcome_text, parse_mode="HTML")

# --- ЗАПУСК БОТА ---
async def main():
    logging.basicConfig(level=logging.INFO)
    print("Бот Помощник RODOMITSа успешно запущен!")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())