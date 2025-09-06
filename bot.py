#!/usr/bin/env python3
# patchlib_telegram_bot.py
# Python 3.10+
# Requires: python-telegram-bot>=20.0
#
# Usage:
#   1) Save this file as patchlib_telegram_bot.py
#   2) Install deps: pip install python-telegram-bot==20.3
#   3) Run: python3 patchlib_telegram_bot.py
#
# Bot flow:
#   /start -> choose library (libanogs.so / libUE4.so)
#   User sends: 0xOFFSET HEX_BYTES
#   Bot replies: PATCH_LIB("libname", "0xOFFSET", "HEX_BYTES");
#   Bot also attaches a patchlib_output.cpp file containing the line.

import logging
import re
import io
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, InputFile
from telegram.ext import (
    ApplicationBuilder,
    CommandHandler,
    CallbackQueryHandler,
    MessageHandler,
    ContextTypes,
    filters,
)

# ------------------ CONFIG ------------------
# Your bot token (as provided)
BOT_TOKEN = "8092212185:AAGQEfUxl1vJMmIykuo8K0x3b_tSR65X-xk"

# Optional: if you want to restrict only certain users, put their Telegram IDs here (as ints)
# Example: ALLOWED_USERS = {123456789, 987654321}
ALLOWED_USERS = None  # set to a set of ints to restrict, or keep None to allow everyone (public)

# Logging
logging.basicConfig(
    format="%(asctime)s - %(levelname)s - %(name)s - %(message)s", level=logging.INFO
)
logger = logging.getLogger(__name__)

# Temporary per-user selection store: {user_id: "libanogs" or "libue4"}
user_selected_lib: dict[int, str] = {}

# ------------------ Helpers ------------------
OFFSET_PATTERN = re.compile(r"^0x[0-9a-fA-F]+$")
# match offset + bytes e.g. "0x2CB470 00 00 80 D2 C0 03 5F D6"
INPUT_PATTERN = re.compile(r"^(0x[0-9A-Fa-f]+)\s+([0-9A-Fa-f]{2}(?:\s+[0-9A-Fa-f]{2})*)$")


def normalize_bytes(byte_str: str) -> str:
    parts = re.findall(r"[0-9A-Fa-f]{2}", byte_str)
    return " ".join(p.upper() for p in parts)


def build_patch_line(libname: str, offset: str, hexbytes: str) -> str:
    return f'PATCH_LIB("{libname}", "{offset}", "{hexbytes}");'


# ------------------ Handlers ------------------
async def start_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    if ALLOWED_USERS and user_id not in ALLOWED_USERS:
        await update.message.reply_text("Sorry, you are not allowed to use this bot.")
        return

    keyboard = [
        [
            InlineKeyboardButton("📌 libanogs.so", callback_data="libanogs"),
            InlineKeyboardButton("🎯 libUE4.so", callback_data="libue4"),
        ]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    await update.message.reply_text(
        "🔹 Choose library first (tap one):",
        reply_markup=reply_markup,
    )


async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    user_id = query.from_user.id
    if ALLOWED_USERS and user_id not in ALLOWED_USERS:
        await query.edit_message_text("Sorry, you are not allowed to use this bot.")
        return

    sel = query.data  # "libanogs" or "libue4"
    user_selected_lib[user_id] = sel

    display_lib = "libanogs.so" if sel == "libanogs" else "libUE4.so"
    await query.edit_message_text(
        text=(
            f"✅ You selected *{display_lib}*.\n\n"
            "Now send the offset + hex in a single message.\n\n"
            "Example:\n`0x2CB470 00 00 80 D2 C0 03 5F D6`"
        ),
        parse_mode="Markdown",
    )


async def text_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    # This handles the user's offset+hex messages
    msg = update.message
    user_id = msg.from_user.id

    if ALLOWED_USERS and user_id not in ALLOWED_USERS:
        await msg.reply_text("Sorry, you are not allowed to use this bot.")
        return

    if user_id not in user_selected_lib:
        await msg.reply_text("⚠️ Please choose a library first using /start.")
        return

    text = msg.text.strip()
    m = INPUT_PATTERN.match(text)
    if not m:
        # Try tolerant parsing: maybe extra spaces or hyphen separators
        parts = text.split()
        if len(parts) >= 2 and OFFSET_PATTERN.match(parts[0]):
            offset = parts[0]
            hexbytes = " ".join(parts[1:])
            hexbytes_norm = normalize_bytes(hexbytes)
            if len(hexbytes_norm) == 0:
                await msg.reply_text(
                    "❌ Couldn't parse hex bytes. Send like:\n`0x2CB470 00 00 80 D2 C0 03 5F D6`",
                    parse_mode="Markdown",
                )
                return
        else:
            await msg.reply_text(
                "❌ Invalid format.\nSend like: `0x2CB470 00 00 80 D2 C0 03 5F D6`",
                parse_mode="Markdown",
            )
            return
    else:
        offset = m.group(1)
        hexbytes_norm = normalize_bytes(m.group(2))

    # Build patch line
    sel = user_selected_lib[user_id]
    libname = "libanogs.so" if sel == "libanogs" else "libUE4.so"
    patch_line = build_patch_line(libname, offset, hexbytes_norm)

    # Reply with the code and also attach a .cpp file
    reply_text = f"✅ Here is your PATCH_LIB code for *{libname}*:\n\n`{patch_line}`"
    await msg.reply_text(reply_text, parse_mode="Markdown")

    cpp_content = "// ================== PATCH LIB START ==================\n" + patch_line + "\n// ================== PATCH LIB END ==================\n"
    bio = io.BytesIO(cpp_content.encode("utf-8"))
    bio.name = "patchlib_output.cpp"
    bio.seek(0)
    await msg.reply_document(document=InputFile(bio), filename=bio.name)

    # Optionally: clear the selected library for user if you want them to re-select next time
    # del user_selected_lib[user_id]


async def unknown_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Unknown command. Use /start to begin.")


# ------------------ Main ------------------
def main():
    app = ApplicationBuilder().token(BOT_TOKEN).build()

    app.add_handler(CommandHandler("start", start_cmd))
    app.add_handler(CallbackQueryHandler(button_handler))
    app.add_handler(MessageHandler(filters.TEXT & (~filters.COMMAND), text_handler))
    app.add_handler(MessageHandler(filters.COMMAND, unknown_cmd))  # any other commands

    logger.info("Bot is starting (polling)...")
    app.run_polling(allowed_updates=None)  # polling mode

if __name__ == "__main__":
    main()