import json
import os
from uuid import uuid4

import config
from bot.session import CartItem, Session, get_session, reset_session
from bot.states import State
from services.whatsapp import WhatsAppService

_catalog: dict = {}

_catalog_path = os.path.join(os.path.dirname(__file__), "..", "data", "products.json")
try:
    with open(_catalog_path, "r", encoding="utf-8") as f:
        _catalog = json.load(f)
except Exception as e:
    print(f"[Handler] Impossible de charger products.json: {e}")

_sheets = None


def _get_sheets():
    global _sheets
    if _sheets is None:
        from services.sheets import SheetsService
        _sheets = SheetsService(config.GOOGLE_CREDENTIALS_FILE, config.GOOGLE_SHEET_ID)
    return _sheets


def _get_text(message: dict) -> str:
    msg_type = message.get("type", "")
    if msg_type == "text":
        return message.get("text", {}).get("body", "").strip()
    if msg_type == "interactive":
        interactive = message.get("interactive", {})
        sub_type = interactive.get("type", "")
        if sub_type == "list_reply":
            return interactive.get("list_reply", {}).get("id", "")
        if sub_type == "button_reply":
            return interactive.get("button_reply", {}).get("id", "")
    return ""


def _truncate(text: str, max_len: int = 24) -> str:
    return text[:max_len] if len(text) > max_len else text


async def _send_main_menu(phone: str, session: Session, wa: WhatsAppService):
    categories = _catalog.get("categories", {})
    rows = []
    for cat_id, cat in categories.items():
        rows.append({
            "id": f"cat_{cat_id}",
            "title": _truncate(f"{cat['emoji']} {cat['label']}"),
            "description": "",
        })
    rows.append({"id": "view_cart", "title": "🛒 Mon panier", "description": ""})

    # Peupler menu_map pour Twilio
    session.menu_map = {str(i + 1): row["id"] for i, row in enumerate(rows)}

    sections = [{"title": "Que cherchez-vous ?", "rows": rows[:10]}]
    session.state = State.MAIN_MENU
    await wa.send_list(
        phone,
        "Bienvenue ! 👋\n\nJe suis le bot de la boutique *Postiches*.\nQue souhaitez-vous voir ?",
        "Voir le catalogue",
        sections,
    )


async def _send_category(phone: str, session: Session, wa: WhatsAppService, cat_id: str):
    categories = _catalog.get("categories", {})
    cat = categories.get(cat_id)
    if not cat:
        await wa.send_text(phone, "Catégorie introuvable. Tapez *menu* pour recommencer.")
        return

    session.selected_category = cat_id
    session.state = State.BROWSE_CATEGORY

    rows = []
    for prod_id, prod in cat.get("products", {}).items():
        stock_label = "✅ En stock" if prod["stock"] > 0 else "❌ Rupture"
        rows.append({
            "id": f"prod_{prod_id}",
            "title": _truncate(prod["name"]),
            "description": f"{prod['price']:,} FCFA — {stock_label}",
        })

    # Peupler menu_map pour Twilio
    session.menu_map = {str(i + 1): row["id"] for i, row in enumerate(rows)}

    sections = [{"title": f"{cat['emoji']} {cat['label']}", "rows": rows[:10]}]
    await wa.send_list(
        phone,
        f"*{cat['emoji']} {cat['label']}*\n\nChoisissez un produit :",
        "Choisir",
        sections,
    )


async def _send_cart_review(phone: str, session: Session, wa: WhatsAppService):
    session.state = State.CART_REVIEW
    if not session.cart:
        btns = [{"id": "continue_shopping", "title": "🛍️ Continuer"}]
        session.menu_map = {"1": "continue_shopping"}
        await wa.send_buttons(phone, "🛒 Votre panier est vide.", btns)
        return

    summary = session.cart_summary()
    btns = [
        {"id": "checkout", "title": "✅ Commander"},
        {"id": "continue_shopping", "title": "🛍️ Continuer"},
        {"id": "clear_cart", "title": "🗑️ Vider"},
    ]
    session.menu_map = {str(i + 1): b["id"] for i, b in enumerate(btns)}
    await wa.send_buttons(phone, f"🛒 *Votre panier*\n\n{summary}", btns)


async def handle_message(phone: str, message: dict, wa: WhatsAppService):
    session = get_session(phone)
    text = _get_text(message)

    if text.lower() in ("menu", "0", "retour", "accueil"):
        session.state = State.IDLE

    # Résoudre chiffre → ID via menu_map (Twilio sandbox)
    if text.isdigit() and text in session.menu_map and session.state != State.SELECT_QUANTITY:
        text = session.menu_map[text]

    try:
        await _dispatch(phone, text, session, wa)
    except Exception as e:
        print(f"[Handler] Exception non gérée pour {phone}: {e}")
        await wa.send_text(phone, "Une erreur est survenue. Tapez *menu* pour recommencer.")


async def _dispatch(phone: str, text: str, session: Session, wa: WhatsAppService):
    state = session.state

    if state == State.IDLE:
        await _send_main_menu(phone, session, wa)

    elif state == State.MAIN_MENU:
        if text.startswith("cat_"):
            cat_id = text[4:]
            await _send_category(phone, session, wa, cat_id)
        elif text == "view_cart":
            await _send_cart_review(phone, session, wa)
        else:
            await _send_main_menu(phone, session, wa)

    elif state == State.BROWSE_CATEGORY:
        if text.startswith("prod_"):
            prod_id = text[5:]
            categories = _catalog.get("categories", {})
            cat = categories.get(session.selected_category, {})
            prod = cat.get("products", {}).get(prod_id)
            if not prod:
                await wa.send_text(phone, "Produit introuvable. Tapez *menu* pour recommencer.")
                return
            # Lire stock depuis Sheets (source de vérité) si disponible
        try:
            live_stock = _get_sheets().get_stock_for_product(prod_id)
            if live_stock is not None:
                prod = {**prod, "stock": live_stock}
        except Exception:
            pass

        if prod["stock"] == 0:
                await wa.send_text(
                    phone,
                    f"😔 Désolé, *{prod['name']}* est actuellement en rupture de stock.\n\nChoisissez un autre produit."
                )
                return
            session.selected_product_id = prod_id
            session.state = State.SELECT_QUANTITY
            await wa.send_text(
                phone,
                f"*{prod['name']}*\nPrix : {prod['price']:,} FCFA\nStock disponible : {prod['stock']}\n\nQuelle quantité souhaitez-vous ? (entrez un chiffre)"
            )
        else:
            await _send_category(phone, session, wa, session.selected_category)

    elif state == State.SELECT_QUANTITY:
        categories = _catalog.get("categories", {})
        cat = categories.get(session.selected_category, {})
        prod = cat.get("products", {}).get(session.selected_product_id)
        if prod:
            try:
                live_stock = _get_sheets().get_stock_for_product(session.selected_product_id)
                if live_stock is not None:
                    prod = {**prod, "stock": live_stock}
            except Exception:
                pass

        try:
            qty = int(text)
            if qty <= 0:
                raise ValueError
        except (ValueError, TypeError):
            await wa.send_text(phone, "Veuillez entrer un nombre valide (ex: 1, 2, 3...).")
            return

        if not prod:
            await wa.send_text(phone, "Produit introuvable. Tapez *menu* pour recommencer.")
            return

        if qty > prod["stock"]:
            await wa.send_text(
                phone,
                f"⚠️ Stock insuffisant. Seulement *{prod['stock']}* disponible(s). Entrez une quantité inférieure."
            )
            return

        existing = next((item for item in session.cart if item.product_id == session.selected_product_id), None)
        if existing:
            existing.qty += qty
        else:
            session.cart.append(CartItem(
                product_id=session.selected_product_id,
                category_id=session.selected_category,
                name=prod["name"],
                price=prod["price"],
                qty=qty,
            ))

        session.state = State.CART_REVIEW
        btns = [
            {"id": "continue_shopping", "title": "🛍️ Continuer"},
            {"id": "view_cart", "title": "🛒 Mon panier"},
            {"id": "checkout", "title": "✅ Commander"},
        ]
        session.menu_map = {str(i + 1): b["id"] for i, b in enumerate(btns)}
        await wa.send_buttons(
            phone,
            f"✅ *{prod['name']} x{qty}* ajouté au panier !\n\nTotal panier : {session.cart_total():,} FCFA",
            btns,
        )

    elif state == State.CART_REVIEW:
        if text == "checkout":
            session.state = State.COLLECT_NAME
            await wa.send_text(phone, "Pour finaliser votre commande, quel est votre *nom complet* ?")
        elif text == "continue_shopping":
            await _send_main_menu(phone, session, wa)
        elif text == "clear_cart":
            session.cart = []
            session.state = State.MAIN_MENU
            await wa.send_text(phone, "🗑️ Panier vidé.")
            await _send_main_menu(phone, session, wa)
        elif text == "view_cart":
            await _send_cart_review(phone, session, wa)
        else:
            await _send_cart_review(phone, session, wa)

    elif state == State.COLLECT_NAME:
        if not text:
            await wa.send_text(phone, "Veuillez entrer votre nom complet.")
            return
        session.client_name = text
        session.state = State.COLLECT_ADDRESS
        await wa.send_text(phone, f"Merci *{session.client_name}* ! 😊\n\nQuel est votre *quartier / adresse de livraison* ?")

    elif state == State.COLLECT_ADDRESS:
        if not text:
            await wa.send_text(phone, "Veuillez entrer votre adresse de livraison.")
            return
        session.client_address = text
        session.state = State.ORDER_CONFIRM

        summary = session.cart_summary()
        recap = (
            f"📋 *Récapitulatif de commande*\n\n"
            f"👤 Nom : {session.client_name}\n"
            f"📍 Adresse : {session.client_address}\n\n"
            f"{summary}\n\n"
            "Confirmez-vous votre commande ?"
        )
        btns = [
            {"id": "order_yes", "title": "✅ Confirmer"},
            {"id": "order_no", "title": "❌ Annuler"},
        ]
        session.menu_map = {str(i + 1): b["id"] for i, b in enumerate(btns)}
        await wa.send_buttons(phone, recap, btns)

    elif state == State.ORDER_CONFIRM:
        if text == "order_yes":
            await _finalize_order(phone, session, wa)
        elif text == "order_no":
            session.cart = []
            reset_session(phone)
            await wa.send_text(phone, "❌ Commande annulée. Tapez *menu* pour recommencer.")
        else:
            await wa.send_buttons(
                phone,
                "Confirmez-vous votre commande ?",
                [
                    {"id": "order_yes", "title": "✅ Confirmer"},
                    {"id": "order_no", "title": "❌ Annuler"},
                ],
            )


async def _finalize_order(phone: str, session: Session, wa: WhatsAppService):
    order_id = f"CMD-{uuid4().hex[:8].upper()}"
    items = [{"name": item.name, "qty": item.qty, "price": item.price} for item in session.cart]
    total = session.cart_total()

    try:
        sheets = _get_sheets()
        sheets.save_order(order_id, session.client_name, phone, items, total)
    except Exception as e:
        print(f"[Handler] save_order erreur: {e}")

    categories = _catalog.get("categories", {})
    low_stock_alerts = []

    for item in session.cart:
        cat = categories.get(item.category_id, {})
        prod = cat.get("products", {}).get(item.product_id)
        if prod:
            prod["stock"] = max(0, prod["stock"] - item.qty)
            try:
                sheets = _get_sheets()
                sheets.update_stock(item.product_id, item.qty)
            except Exception as e:
                print(f"[Handler] update_stock erreur: {e}")
            if prod["stock"] <= prod.get("alert_threshold", 2):
                low_stock_alerts.append(f"⚠️ {prod['name']} — stock restant : {prod['stock']}")

    await wa.send_text(
        phone,
        f"🎉 *Commande confirmée !*\n\n"
        f"Numéro de commande : *{order_id}*\n"
        f"Total : *{total:,} FCFA*\n\n"
        f"Nous vous contacterons pour organiser la livraison.\n"
        f"Merci pour votre confiance ! 🙏"
    )

    merchant_msg = (
        f"🛍️ *Nouvelle commande — {order_id}*\n\n"
        f"👤 Client : {session.client_name}\n"
        f"📱 Téléphone : {phone}\n"
        f"📍 Adresse : {session.client_address}\n\n"
        f"*Produits :*\n" +
        "\n".join(f"• {item['name']} x{item['qty']} — {item['price'] * item['qty']:,} FCFA" for item in items) +
        f"\n\n*Total : {total:,} FCFA*"
    )

    if low_stock_alerts:
        merchant_msg += "\n\n" + "\n".join(low_stock_alerts)

    if config.MERCHANT_PHONE:
        await wa.send_text(config.MERCHANT_PHONE, merchant_msg)

    reset_session(phone)
