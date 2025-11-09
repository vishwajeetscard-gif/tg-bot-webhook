import asyncio
import os
import sqlite3
from contextlib import closing

from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command, CommandObject
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from aiogram.enums import ChatMemberStatus

BOT_TOKEN = os.getenv('BOT_TOKEN')
if not BOT_TOKEN:
    raise RuntimeError('BOT_TOKEN is required')

def _intenv(key, default=None):
    v = os.getenv(key)
    if v is None or v == '':
        return default
    try:
        return int(v)
    except Exception:
        return default

CHANNEL_1_ID = _intenv('CHANNEL_1_ID')
CHANNEL_2_ID = _intenv('CHANNEL_2_ID')
CHANNEL_1_INVITE = os.getenv('CHANNEL_1_INVITE', '')
CHANNEL_2_INVITE = os.getenv('CHANNEL_2_INVITE', '')
ADMIN_IDS = {int(x.strip()) for x in os.getenv('ADMIN_IDS', '').split(',') if x.strip()}
SUCCESS_MESSAGE = os.getenv('SUCCESS_MESSAGE', '✅ Access granted!')

DB_PATH = 'users.db'

def init_db():
    with closing(sqlite3.connect(DB_PATH)) as conn:
        c = conn.cursor()
        c.execute(
            'CREATE TABLE IF NOT EXISTS users ('
            'user_id INTEGER PRIMARY KEY, '
            'joined_ok INTEGER DEFAULT 0, '
            'created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP, '
            'updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)'
        )
        conn.commit()

def add_or_update_user(user_id, ok=False):
    with closing(sqlite3.connect(DB_PATH)) as conn:
        c = conn.cursor()
        c.execute('SELECT user_id FROM users WHERE user_id=?', (user_id,))
        exists = c.fetchone()
        if exists:
            c.execute('UPDATE users SET joined_ok=?, updated_at=CURRENT_TIMESTAMP WHERE user_id=?', (1 if ok else 0, user_id))
        else:
            c.execute('INSERT INTO users (user_id, joined_ok) VALUES (?,?)', (user_id, 1 if ok else 0))
        conn.commit()

def all_users():
    with closing(sqlite3.connect(DB_PATH)) as conn:
        c = conn.cursor()
        c.execute('SELECT user_id FROM users')
        return [row[0] for row in c.fetchall()]

bot = Bot(BOT_TOKEN)
dp = Dispatcher()

def join_keyboard():
    kb = [
        [InlineKeyboardButton(text='Join Channel 1', url=CHANNEL_1_INVITE or 'https://t.me')],
        [InlineKeyboardButton(text='Join Channel 2', url=CHANNEL_2_INVITE or 'https://t.me')],
        [InlineKeyboardButton(text='✅ Check', callback_data='check')]
    ]
    return InlineKeyboardMarkup(inline_keyboard=kb)

async def is_member(user_id: int, chat_id: int) -> bool:
    try:
        member = await bot.get_chat_member(chat_id, user_id)
        return member.status in {ChatMemberStatus.MEMBER, ChatMemberStatus.ADMINISTRATOR, ChatMemberStatus.CREATOR}
    except Exception:
        return False

async def joined_both(user_id: int) -> bool:
    if CHANNEL_1_ID is None or CHANNEL_2_ID is None:
        return False
    a = await is_member(user_id, CHANNEL_1_ID)
    b = await is_member(user_id, CHANNEL_2_ID)
    return a and b

@dp.message(Command('start'))
async def start(message: Message):
    add_or_update_user(message.from_user.id, ok=False)
    text = (
        'Welcome!\n'
        "Join both channels using the buttons below, then tap '✅ Check'."
    )
    await message.answer(text, reply_markup=join_keyboard())

@dp.callback_query(F.data == 'check')
async def check_member(callback: CallbackQuery):
    user_id = callback.from_user.id
    ok = await joined_both(user_id)
    if ok:
        add_or_update_user(user_id, ok=True)
        await callback.message.edit_text(SUCCESS_MESSAGE)
    else:
        await callback.answer('You have not joined both channels OR bot is not admin.', show_alert=True)

@dp.message(Command('broadcast'))
async def broadcast(message: Message, command: CommandObject):
    if message.from_user.id not in ADMIN_IDS:
        await message.answer('Not allowed.')
        return
    text = (command.args or '').strip()
    if not text:
        await message.answer('Usage: /broadcast Your message')
        return
    users = all_users()
    sent, failed = 0, 0
    for uid in users:
        try:
            await bot.send_message(uid, text)
            sent += 1
        except Exception:
            failed += 1
    await message.answer(f'✅ Sent: {sent} | ❌ Failed: {failed}')

async def main():
    if CHANNEL_1_ID is None or CHANNEL_2_ID is None:
        print('ERROR: Set CHANNEL_1_ID and CHANNEL_2_ID to numeric IDs (start with -100).')
    if not CHANNEL_1_INVITE or not CHANNEL_2_INVITE:
        print('WARNING: Set CHANNEL_1_INVITE and CHANNEL_2_INVITE for the join buttons.')
    init_db()
    print('Bot running...')
    await dp.start_polling(bot)

if __name__ == '__main__':
    asyncio.run(main())
