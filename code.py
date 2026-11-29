import asyncio
import logging
import os
from datetime import datetime
from zoneinfo import ZoneInfo
from decimal import Decimal

from web3 import Web3
from telegram import (
    Update,
    InlineKeyboardButton,
    InlineKeyboardMarkup
)
from telegram.constants import ParseMode
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
    ContextTypes,
    filters
)

# ================= CONFIGURATION =================

BOT_TOKEN = os.getenv("BOT_TOKEN")

BSC_RPC = "https://bsc-dataseed.binance.org/"

# Official USDT BEP20 contract
USDT_CONTRACT = Web3.to_checksum_address(
    "0x55d398326f99059fF775485246999027B3197955"
)

ABI = [{
    "constant": True,
    "inputs": [{"name": "account", "type": "address"}],
    "name": "balanceOf",
    "outputs": [{"name": "", "type": "uint256"}],
    "type": "function"
}, {
    "constant": True,
    "inputs": [],
    "name": "decimals",
    "outputs": [{"name": "", "type": "uint8"}],
    "type": "function"
}]

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

w3 = Web3(Web3.HTTPProvider(BSC_RPC, request_kwargs={"timeout": 15}))

contract = w3.eth.contract(
    address=USDT_CONTRACT,
    abi=ABI
)

# ================= BALANCE CHECK =================

def get_balance(address):
    if not w3.is_connected():
        raise Exception("BSC network connection failed")

    wallet = Web3.to_checksum_address(address)

    raw_balance = contract.functions.balanceOf(wallet).call()
    decimals = contract.functions.decimals().call()

    return Decimal(raw_balance) / (Decimal(10) ** decimals)


# ================= KEYBOARD =================

def keyboard(address):
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton(
                "🔄 Refresh Balance",
                callback_data=f"refresh:{address}"
            )
        ],
        [
            InlineKeyboardButton(
                "🔍 Check Another Wallet",
                callback_data="another"
            )
        ]
    ])


# ================= BALANCE MESSAGE =================

def make_message(address, balance):
    short_address = address[:8] + "..." + address[-6:]

    now = datetime.now(
        ZoneInfo("Asia/Kolkata")
    ).strftime("%d %b %Y • %I:%M:%S %p")

    return (
        "💎 <b>USDT WALLET TRACKER</b>\n"
        "━━━━━━━━━━━━━━━━━━━━\n\n"
        "💰 <b>WALLET BALANCE</b>\n"
        f"<code>{balance:,.6f}</code> <b>USDT</b>\n\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        "🌐 <b>Network:</b> BNB Smart Chain\n"
        "🪙 <b>Token:</b> Tether USD\n"
        f"👛 <b>Wallet:</b> <code>{short_address}</code>\n"
        f"🕒 <b>Updated:</b> {now}\n"
        "━━━━━━━━━━━━━━━━━━━━\n\n"
        "🟢 <b>Status:</b> Successfully fetched\n"
        "🔐 <i>Read-only wallet tracking</i>"
    )


# ================= START COMMAND =================

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = (
        "👋 <b>WELCOME TO USDT TRACKER</b>\n\n"
        "💎 Check any wallet's USDT balance "
        "on the BNB Smart Chain.\n\n"
        "📌 <b>How to use:</b>\n"
        "1️⃣ Copy your BEP20 wallet address.\n"
        "2️⃣ Send the address here.\n"
        "3️⃣ Get your live USDT balance.\n\n"
        "⚡ Instant checking • Refresh button\n"
        "🔒 No private key required.\n\n"
        "👇 <b>Send your BEP20 wallet address:</b>"
    )

    await update.message.reply_text(
        text,
        parse_mode=ParseMode.HTML
    )


# ================= ADDRESS HANDLER =================

async def check_wallet(update, context, address=None):
    if address is None:
        address = update.message.text.strip()

    if not Web3.is_address(address):
        if update.message:
            await update.message.reply_text(
                "❌ <b>Invalid BEP20 address!</b>\n\n"
                "Please send a valid 0x wallet address.",
                parse_mode=ParseMode.HTML
            )
        return

    address = Web3.to_checksum_address(address)

    status = None

    if update.message:
        status = await update.message.reply_text(
            "⏳ <b>Checking USDT balance...</b>\n"
            "Connecting to BNB Smart Chain.",
            parse_mode=ParseMode.HTML
        )

    try:
        balance = await asyncio.to_thread(
            get_balance, address
        )

        message = make_message(address, balance)

        if status:
            await status.edit_text(
                message,
                parse_mode=ParseMode.HTML,
                reply_markup=keyboard(address)
            )
        else:
            await update.callback_query.edit_message_text(
                message,
                parse_mode=ParseMode.HTML,
                reply_markup=keyboard(address)
            )

    except Exception as e:
        logger.exception("Balance check failed")

        error = (
            "⚠️ <b>Unable to fetch balance</b>\n\n"
            "The BNB Smart Chain RPC may be busy.\n"
            "Please try again shortly."
        )

        if status:
            await status.edit_text(
                error,
                parse_mode=ParseMode.HTML,
                reply_markup=keyboard(address)
            )
        else:
            await update.callback_query.edit_message_text(
                error,
                parse_mode=ParseMode.HTML,
                reply_markup=keyboard(address)
            )


# ================= BUTTON HANDLER =================

async def button_handler(update, context):
    query = update.callback_query
    await query.answer()

    data = query.data

    if data == "another":
        await query.message.reply_text(
            "👛 <b>Send another BEP20 wallet address:</b>",
            parse_mode=ParseMode.HTML
        )
        return

    if data.startswith("refresh:"):
        address = data.split(":", 1)[1]
        await check_wallet(update, context, address)


# ================= MAIN =================

async def main():
    if not BOT_TOKEN:
        raise RuntimeError("Set BOT_TOKEN environment variable")

    app = Application.builder().token(BOT_TOKEN).build()

    app.add_handler(CommandHandler("start", start))

    app.add_handler(
        MessageHandler(
            filters.TEXT & ~filters.COMMAND,
            check_wallet
        )
    )

    app.add_handler(
        CallbackQueryHandler(button_handler)
    )

    print("USDT Tracker Bot is running...")

    await app.initialize()
    await app.start()
    await app.updater.start_polling()

    try:
        await asyncio.Event().wait()
    finally:
        await app.updater.stop()
        await app.stop()
        await app.shutdown()


if __name__ == "__main__":
    asyncio.run(main())
      
