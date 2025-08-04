import sqlite3
import feedparser
import re
from urllib.parse import urlparse
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ApplicationBuilder, CommandHandler, CallbackQueryHandler, ContextTypes

# === CONFIGURATION ===
TOKEN = "8237640897:AAEIrzvLB5oEimE3jFsmU8wPdXMKr2G8wgo"

TRUSTED_SOURCES = {
    "bbc.com": "BBC Sport",
    "skysports.com": "Sky Sports",
    "football.london": "Football London",
    "metro.co.uk": "Metro",
    "standard.co.uk": "Evening Standard",
    "arsenal.com": "Arsenal FC",
    "theathletic.com": "The Athletic"
}

SEARCH_TERMS = [
    "arsenal transfer", "arsenal transfer news", "arsenal transfer rumors",
    "arsenal signings", "arsenal linked with", "arsenal new player",
    "arsenal agree deal", "arsenal completes transfer", "arsenal targets"
]

SOURCE_FEEDS = {
    "bbc.com": "http://feeds.bbci.co.uk/sport/football/rss.xml",
    "skysports.com": "https://www.skysports.com/rss/12040"
}

# === DATABASE SETUP ===
def init_db():
    with sqlite3.connect("subscribers.db") as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS subscribers (
                user_id INTEGER PRIMARY KEY
            )
        """)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS seen_news (
                news TEXT,
                link TEXT PRIMARY KEY
            )
        """)

def add_subscriber(uid):
    with sqlite3.connect("subscribers.db") as conn:
        conn.execute("INSERT OR IGNORE INTO subscribers (user_id) VALUES (?)", (uid,))

def remove_subscriber(uid):
    with sqlite3.connect("subscribers.db") as conn:
        conn.execute("DELETE FROM subscribers WHERE user_id = ?", (uid,))

def get_subscribers():
    with sqlite3.connect("subscribers.db") as conn:
        return [r[0] for r in conn.execute("SELECT user_id FROM subscribers")]

def has_seen(link):
    with sqlite3.connect("subscribers.db") as conn:
        return conn.execute("SELECT 1 FROM seen_news WHERE link = ?", (link,)).fetchone() is not None

def mark_seen(news, link):
    with sqlite3.connect("subscribers.db") as conn:
        conn.execute("INSERT OR IGNORE INTO seen_news (news, link) VALUES (?, ?)", (news, link))

# === NEWS PROCESSING HELPERS ===
def parse_source(link):
    dom = urlparse(link).netloc.replace("www.", "")
    return TRUSTED_SOURCES.get(dom, dom.title())

def infer_status(title):
    t = title.lower()
    if any(w in t for w in ["confirmed", "deal agreed", "joins arsenal", "completed"]):
        return "Confirmed"
    if any(w in t for w in ["linked", "interested", "rumor", "target", "keen"]):
        return "Rumor"
    return "Rumor"

def extract_player(title):
    m = re.search(r"([A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)\s+(?:to|joins)\s+Arsenal", title)
    return m.group(1) if m else title.split(":")[0]

# === FETCH & STORE FUNCTION ===
def fetch_and_store_news():
    items = []
    count = 0

    # 1) Google News RSS search
    query = "+OR+".join(term.replace(" ", "+") for term in SEARCH_TERMS)
    feed = feedparser.parse(f"https://news.google.com/rss/search?q={query}")
    entries = feed.entries

    # 2) Add also direct source RSS feeds
    for dom, url in SOURCE_FEEDS.items():
        entries.extend(feedparser.parse(url).entries)

    # 3) Process entries in order
    for entry in entries:
        link = entry.link
        title = entry.title

        if has_seen(link):
            continue
        if not any(dom in link for dom in TRUSTED_SOURCES):
            continue

        player = extract_player(title)
        status = infer_status(title)
        source = parse_source(link)
        news_line = f"{player}   ({status}) ({source})"
        count += 1
        items.append(f"{count}. {news_line}")
        mark_seen(news_line, link)
        if count >= 15:
            break

    return items

# === TELEGRAM BOT HANDLERS ===
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    kb = [
        [InlineKeyboardButton("Subscribe ✅", callback_data='subscribe')],
        [InlineKeyboardButton("Unsubscribe ❌", callback_data='unsubscribe')],
        [InlineKeyboardButton("Get News 📰", callback_data='news')],
        [InlineKeyboardButton("Close ❌", callback_data='close')]
    ]
    reply = InlineKeyboardMarkup(kb)
    await update.message.reply_text("🔴 Arsenal News Bot — Choose an option:", reply_markup=reply)

async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    uid = q.from_user.id

    if q.data == 'subscribe':
        add_subscriber(uid)
        await q.edit_message_text("✅ You’re subscribed.")
    elif q.data == 'unsubscribe':
        remove_subscriber(uid)
        await q.edit_message_text("❌ You’ve been unsubscribed.")
    elif q.data == 'news':
        lines = fetch_and_store_news()
        reply = "\n".join(lines) if lines else "No new news found."
        await q.edit_message_text(reply)
    elif q.data == 'close':
        await q.message.delete()

# === MAIN ENTRY ===
if __name__ == "__main__":
    init_db()

    app = ApplicationBuilder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CallbackQueryHandler(button_handler))

    print("🤖 Bot running. Use /start in Telegram.")
    app.run_polling()

with sqlite3.connect("subscribers.db") as conn:
    conn.execute("DROP TABLE IF EXISTS seen_news")
