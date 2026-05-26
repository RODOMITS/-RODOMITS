import asyncio
import logging
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import CommandStart
from aiogram.utils.keyboard import InlineKeyboardBuilder

# Токен твоего бота от @BotFather
TOKEN = "8729448682:AAHPm050APFUCbGLsV8eBKNfHgJiNB-gOto"

bot = Bot(token=TOKEN)
dp = Dispatcher()

# База данных в памяти чата
db = {}

def init_chat_db(chat_id: int, chat_title: str = "Группа"):
    if chat_id not in db:
        db[chat_id] = {"channel": None, "users": set(), "reputation": {}}
        print(f"[БАЗА] Создана запись для чата: '{chat_title}' (ID: {chat_id})")

# --- РАБОТА В ЛС ---
@dp.message(F.chat.type == "private", CommandStart())
async def cmd_start(message: types.Message):
    user = message.from_user
    print(f"[ЛС] Юзер @{user.username or user.id} ({user.full_name}) нажал /start")
    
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

# --- МОНИТОРИНГ ЧАТА ---
@dp.message(F.chat.type.in_({"group", "supergroup"}))
async def track_activity(message: types.Message):
    chat_id = message.chat.id
    chat_title = message.chat.title
    user = message.from_user
    
    init_chat_db(chat_id, chat_title)
    
    if not user.is_bot:
        db[chat_id]["users"].add(user.id)

    # 1. Проверка подписки
    target_channel = db[chat_id]["channel"]
    if target_channel and not user.is_bot:
        try:
            member = await bot.get_chat_member(chat_id=target_channel, user_id=user.id)
            if member.status in ["left", "kicked"]:
                # ПИШЕМ В КОНСОЛЬ, ЧТО ЮЗЕР НЕ ПОДПИСАН
                print(f"[ЧЕК] Юзер @{user.username or user.id} в чате '{chat_title}' НЕ подписан на канал {target_channel}!")
                
                user_mention = user.mention_html()
                await message.answer(
                    f"{user_mention}, ты не подписан на эти каналы! {target_channel}",
                    parse_mode="HTML"
                )
                return
        except Exception as e:
            print(f"[ОШИБКА ЧЕКА] Не удалось проверить подписку у @{user.username}. Возможно, бот не админ в канале {target_channel}. Ошибка: {e}")

    # 2. Система Репутации
    if message.reply_to_message and not message.reply_to_message.from_user.is_bot:
        text = message.text.lower().strip() if message.text else ""
        if text in ["+", "спасибо", "респект", "от души"]:
            from_user = user
            to_user = message.reply_to_message.from_user
            
            if from_user.id == to_user.id:
                await message.reply("Эй, самому себе репутацию крутить нельзя! 😂")
                return
                
            rep = db[chat_id]["reputation"]
            rep[to_user.id] = rep.get(to_user.id, 0) + 1
            
            print(f"[РЕПУТАЦИЯ] В чате '{chat_title}' @{from_user.username} поднял реп @{to_user.username} (Стало: {rep[to_user.id]})")
            
            await message.answer(
                f"🔥 {from_user.mention_html()} поднял репутацию {to_user.mention_html()}!\n"
                f"Теперь у него <b>{rep[to_user.id]}</b> реп.",
                parse_mode="HTML"
            )

    # Передаем управление хендлеру текстовых команд
    await handle_text_commands(message)

# --- ХЕНДЛЕР ТЕКСТОВЫХ КОМАНД ---
async def handle_text_commands(message: types.Message):
    chat_id = message.chat.id
    chat_title = message.chat.title
    user = message.from_user
    text = message.text or ""
    
    # КОМАНДА: Установить канал
    if text.lower().startswith("установить канал"):
        lines = text.split("\n")
        if len(lines) > 1 and lines[1].strip():
            channel_id = lines[1].strip()
            if not channel_id.startswith("@") and not channel_id.startswith("-100"):
                channel_id = "@" + channel_id
            
            db[chat_id]["channel"] = channel_id
            print(f"[КОМАНДА] В чате '{chat_title}' юзер @{user.username} установил канал: {channel_id}")
            await message.reply(f"Теперь все участники должны быть подписаны на {channel_id}! Чтобы отключить напиши Установить канал и пустоту.")
        else:
            db[chat_id]["channel"] = None
            print(f"[КОМАНДА] В чате '{chat_title}' юзер @{user.username} ОТКЛЮЧИЛ привязанный канал")
            await message.reply("Обязательный канал успешно отключен.")

    # КОМАНДА: Пинг
    elif text.lower() == "пинг":
        users_to_ping = db[chat_id]["users"]
        print(f"[КОМАНДА] В чате '{chat_title}' юзер @{user.username} вызвал ПИНГ. Найдено активных юзеров в базе: {len(users_to_ping)}")
        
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

    # КОМАНДА: Топ репутации
    elif text.lower() == "топ реп":
        print(f"[КОМАНДА] В чате '{chat_title}' юзер @{user.username} запросил 'топ реп'")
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

# --- ПРИВЕТСТВИЕ ---
@dp.message(F.new_chat_members)
async def welcome_new_members(message: types.Message):
    chat_id = message.chat.id
    chat_title = message.chat.title
    init_chat_db(chat_id, chat_title)
    
    for member in message.new_chat_members:
        if member.is_bot:
            continue
        db[chat_id]["users"].add(member.id)
        
        print(f"[ВХОД] В чат '{chat_title}' зашел новый юзер: @{member.username or member.id}")
        
        welcome_text = (
            f"Сап, {member.mention_html()}! Добро пожаловать в чат RODOMITSа! 🎬\n"
            f"Располагайся, общайся. Напиши '+' в ответ на сообщение соседа, чтобы накинуть ему репутации!"
        )
        await message.answer(welcome_text, parse_mode="HTML")

async def main():
    logging.basicConfig(level=logging.INFO)
    print("\n" + "="*40)
    print(" Бот Помощник RODOMITSа успешно запущен!")
    print("="*40 + "\n")
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
