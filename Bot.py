# bot.py
import logging
from telegram import (
    Update, InlineKeyboardButton, InlineKeyboardMarkup,
    InputMediaPhoto
)
from telegram.ext import (
    ApplicationBuilder, CommandHandler, CallbackQueryHandler,
    ContextTypes, MessageHandler, filters
)
from decimal import Decimal

# ---------- CONFIG ----------
BOT_TOKEN = "YOUR_BOT_TOKEN"
OWNER_ID = 123456789  # Remplace par ton Telegram ID (entier)

# Exemple de catalogue : modifie à ta guise.
# image peut être une URL publique ou file_id Telegram
PRODUCTS = [
    {"id": "p1", "title": "Produit A", "desc": "Description courte A", "price": Decimal("9.90"), "image": None},
    {"id": "p2", "title": "Produit B", "desc": "Description courte B", "price": Decimal("19.90"), "image": None},
    {"id": "p3", "title": "Produit C", "desc": "Description courte C", "price": Decimal("29.00"), "image": None},
]

# Logging
logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s", level=logging.INFO
)

# In-memory user carts (format: {user_id: {product_id: qty, ...}})
USER_CARTS = {}

# ---------- HELPERS ----------
def find_product(pid):
    for p in PRODUCTS:
        if p["id"] == pid:
            return p
    return None

def format_price(p: Decimal) -> str:
    return f"{p:.2f}€"

def cart_summary(user_id):
    cart = USER_CARTS.get(user_id, {})
    if not cart:
        return "🛒 Ton panier est vide."
    lines = []
    total = Decimal("0.00")
    for pid, qty in cart.items():
        prod = find_product(pid)
        if not prod:
            continue
        sub = prod["price"] * qty
        lines.append(f"{prod['title']} x{qty} — {format_price(sub)}")
        total += sub
    lines.append(f"\nTotal : *{format_price(total)}*")
    return "\n".join(lines)

# ---------- HANDLERS ----------
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    keyboard = [
        [InlineKeyboardButton("🛍️ Catalogue", callback_data="catalog")],
        [InlineKeyboardButton("🧾 Mon panier", callback_data="view_cart"),
         InlineKeyboardButton("📦 Passer commande", callback_data="checkout")],
        [InlineKeyboardButton("📞 Contact", callback_data="contact"),
         InlineKeyboardButton("ℹ️ Infos", callback_data="info")]
    ]
    await update.message.reply_text("Bienvenue 👋\nChoisis une option :", reply_markup=InlineKeyboardMarkup(keyboard))

# Affiche le catalogue : une carte par produit
async def catalog_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    user_id = query.from_user.id

    # Si tu veux envoyer les images en media group, adapte ici; pour simplicité on envoie un message par produit
    for prod in PRODUCTS:
        text = f"*{prod['title']}*\n{prod['desc']}\nPrix : *{format_price(prod['price'])}*"
        buttons = [
            [InlineKeyboardButton("➕ Ajouter au panier", callback_data=f"add_{prod['id']}")],
            [InlineKeyboardButton("← Retour au menu", callback_data="main_menu")]
        ]
        if prod["image"]:
            # envoie photo avec caption
            await context.bot.send_photo(chat_id=user_id, photo=prod["image"], caption=text, parse_mode="Markdown", reply_markup=InlineKeyboardMarkup(buttons))
        else:
            await context.bot.send_message(chat_id=user_id, text=text, parse_mode="Markdown", reply_markup=InlineKeyboardMarkup(buttons))

# Ajouter produit dans le panier
async def add_to_cart(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    user_id = query.from_user.id
    data = query.data  # ex: add_p1
    pid = data.split("_", 1)[1]
    prod = find_product(pid)
    if not prod:
        await query.edit_message_text("Produit introuvable.")
        return

    cart = USER_CARTS.setdefault(user_id, {})
    cart[pid] = cart.get(pid, 0) + 1
    await query.edit_message_text(f"✅ *{prod['title']}* ajouté au panier.\n\n{cart_summary(user_id)}", parse_mode="Markdown")

# Voir panier
async def view_cart(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    user_id = query.from_user.id
    summary = cart_summary(user_id)
    keyboard = [
        [InlineKeyboardButton("➕ Ajouter +", callback_data="catalog")],
        [InlineKeyboardButton("🗑️ Vider le panier", callback_data="clear_cart"),
         InlineKeyboardButton("📦 Passer commande", callback_data="checkout")],
        [InlineKeyboardButton("← Menu", callback_data="main_menu")]
    ]
    await query.edit_message_text(summary, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")

# Vider le panier
async def clear_cart(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    user_id = query.from_user.id
    USER_CARTS[user_id] = {}
    await query.edit_message_text("🗑️ Panier vidé. ")

# Checkout -> on demande confirmation d'envoi (nom + adresse optionnelle)
async def checkout_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    user_id = query.from_user.id
    cart = USER_CARTS.get(user_id, {})
    if not cart:
        await query.edit_message_text("Ton panier est vide. Ajoute des produits avant de passer commande.", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("🛍️ Voir le catalogue", callback_data="catalog"), InlineKeyboardButton("← Menu", callback_data="main_menu")]]))
        return

    # On commence le flow de commande
    context.user_data["checkout_step"] = "ask_name"
    await query.edit_message_text("📦 Passer commande\n\n👉 Quel nom / pseudo souhaites-tu afficher pour la commande ?")

# Réception des messages pendant le flow (nom / adresse / confirmation)
async def message_flow(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.message.from_user.id
    step = context.user_data.get("checkout_step")
    if not step:
        await update.message.reply_text("Utilise /start pour ouvrir le menu.")
        return

    if step == "ask_name":
        context.user_data["cust_name"] = update.message.text.strip()
        context.user_data["checkout_step"] = "ask_contact"
        await update.message.reply_text("📱 Parfait. Donne un contact (téléphone ou Telegram) pour la commande :")

    elif step == "ask_contact":
        context.user_data["cust_contact"] = update.message.text.strip()
        context.user_data["checkout_step"] = "ask_notes"
        await update.message.reply_text("📝 Besoin d'ajouter des précisions ? (ex: quantité, préférence). Si non, réponds 'non'.")

    elif step == "ask_notes":
        notes = update.message.text.strip()
        context.user_data["cust_notes"] = "" if notes.lower() in ["non", "n", "pas"] else notes

        # Construire le récapitulatif
        cart = USER_CARTS.get(user_id, {})
        lines = []
        total = Decimal("0.00")
        for pid, qty in cart.items():
            p = find_product(pid)
            if not p:
                continue
            sub = p["price"] * qty
            lines.append(f"{p['title']} x{qty} — {format_price(sub)}")
            total += sub
        lines_text = "\n".join(lines)
        summary = f"📦 *Récapitulatif de ta commande :*\n\n{lines_text}\n\n*Total : {format_price(total)}*\n\nNom : {context.user_data.get('cust_name')}\nContact : {context.user_data.get('cust_contact')}\nNotes : {context.user_data.get('cust_notes') or '-'}"

        keyboard = [
            [InlineKeyboardButton("✅ Confirmer la commande", callback_data="confirm_order")],
            [InlineKeyboardButton("❌ Annuler", callback_data="cancel_order")]
        ]
        context.user_data["checkout_summary"] = summary
        await update.message.reply_text(summary, parse_mode="Markdown", reply_markup=InlineKeyboardMarkup(keyboard))
        context.user_data["checkout_step"] = "confirm"

# Confirmation finale par bouton
async def confirm_order(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    user_id = query.from_user.id
    summary = context.user_data.get("checkout_summary")
    if not summary:
        await query.edit_message_text("Erreur : résumé introuvable.")
        return

    # Envoie au propriétaire
    await context.bot.send_message(OWNER_ID, f"📥 *Nouvelle commande*\n\n{summary}", parse_mode="Markdown")

    # Confirmation utilisateur
    await query.edit_message_text("✅ Ta commande a bien été envoyée. Merci !\nTu recevras bientôt une réponse.")

    # Vider panier et reset flow
    USER_CARTS[user_id] = {}
    context.user_data.pop("checkout_step", None)
    context.user_data.pop("checkout_summary", None)
    context.user_data.pop("cust_name", None)
    context.user_data.pop("cust_contact", None)
    context.user_data.pop("cust_notes", None)

# Annuler commande en cours
async def cancel_order(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    context.user_data.pop("checkout_step", None)
    context.user_data.pop("checkout_summary", None)
    await query.edit_message_text("✔️ Commande annulée.")

# Menu principal handler (retour menu)
async def main_menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    keyboard = [
        [InlineKeyboardButton("🛍️ Catalogue", callback_data="catalog")],
        [InlineKeyboardButton("🧾 Mon panier", callback_data="view_cart"),
         InlineKeyboardButton("📦 Passer commande", callback_data="checkout")],
        [InlineKeyboardButton("📞 Contact", callback_data="contact"),
         InlineKeyboardButton("ℹ️ Infos", callback_data="info")]
    ]
    await query.edit_message_text("Menu principal :", reply_markup=InlineKeyboardMarkup(keyboard))

# Contact / infos
async def contact_info(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    text = "📞 Contact:\n@TonPseudo\nDisponible 24/7"
    await query.edit_message_text(text)

async def info_info(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    text = "ℹ️ Informations :\n• Réponse rapide\n• Commandes traitées sous 24h\n• Canal officiel"
    await query.edit_message_text(text)

# Dispatcher callback router
async def callback_router(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    data = query.data

    if data == "catalog":
        return await catalog_handler(update, context)
    if data and data.startswith("add_"):
        return await add_to_cart(update, context)
    if data == "view_cart":
        return await view_cart(update, context)
    if data == "clear_cart":
        return await clear_cart(update, context)
    if data == "checkout":
        return await checkout_start(update, context)
    if data == "confirm_order":
        return await confirm_order(update, context)
    if data == "cancel_order":
        return await cancel_order(update, context)
    if data == "main_menu":
        return await main_menu(update, context)
    if data == "contact":
        return await contact_info(update, context)
    if data == "info":
        return await info_info(update, context)

    await query.answer()
    await query.edit_message_text("Action non reconnue.")

# /cart command quick view
async def cmd_cart(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.message.from_user.id
    await update.message.reply_text(cart_summary(user_id), parse_mode="Markdown")

# Start the bot
def main():
    app = ApplicationBuilder().token(BOT_TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("cart", cmd_cart))
    app.add_handler(CallbackQueryHandler(callback_router))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, message_flow))

    print("Bot démarré...")
    app.run_polling()

if __name__ == "__main__":
    main()
