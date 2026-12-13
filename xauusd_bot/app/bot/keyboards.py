from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, KeyboardButton, ReplyKeyboardMarkup

B_ANALYSIS = "📊 XAUUSD Analysis"
B_BUY = "🟢 BUY Signals"
B_SELL = "🔴 SELL Signals"
B_TREND = "📈 Market Trend"
B_AI = "🧠 AI Analysis"
B_LIVE = "📉 Live Market Data"
B_HISTORY = "📋 Signal History"
B_STATS = "📊 Performance Statistics"
B_SETTINGS = "⚙️ Settings"
B_PREMIUM = "👑 Premium"


def main_menu() -> ReplyKeyboardMarkup:
    rows = [[B_ANALYSIS], [B_BUY, B_SELL], [B_TREND, B_AI], [B_LIVE, B_HISTORY], [B_STATS],
            [B_SETTINGS, B_PREMIUM]]
    return ReplyKeyboardMarkup(keyboard=[[KeyboardButton(text=t) for t in r] for r in rows], resize_keyboard=True)


def tf_choice(prefix: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="M15", callback_data=f"{prefix}:M15"),
        InlineKeyboardButton(text="M5", callback_data=f"{prefix}:M5"),
        InlineKeyboardButton(text="🔄", callback_data=f"{prefix}:refresh")]])


def settings_kb(notifications: bool) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text=("🔔 Signallar: ON" if notifications else "🔕 Signallar: OFF"),
                             callback_data="set:notif")]])
