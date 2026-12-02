from decimal import Decimal

from aiogram import F, Router
from aiogram.exceptions import TelegramAPIError, TelegramBadRequest
from aiogram.filters import Command, CommandStart
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder

from clio.application.shop import Product, Shop
from clio.bot.contact import admin_contact_url
from clio.config import Settings
from clio.infrastructure.pallas import PallasError
from clio.infrastructure.store import STATUSES, StoreError

router = Router()
router.message.filter(F.chat.type == "private")
router.callback_query.filter(F.message.chat.type == "private")
WELCOME = "Добро пожаловать в Clio, Please!"
PAGE = 6


def menu() -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    for text, data in [
        ("Каталог ChatGPT", "catalog:0"), ("Корзина", "nav:cart"),
        ("Мои заявки", "orders:0"), ("Поддержка", "nav:support"),
    ]:
        kb.button(text=text, callback_data=data)
    kb.adjust(1, 2, 1)
    return kb.as_markup()


def contact_screen(
    username: str | None, *, checkout: bool = False
) -> tuple[str, InlineKeyboardMarkup]:
    kb = InlineKeyboardBuilder()
    url = admin_contact_url(username)
    if url:
        text = (
            "Оформление заказа\n\nОплата в боте пока недоступна. "
            "Напишите администратору, чтобы уточнить детали заказа."
            if checkout else "Поддержка\n\nНапишите администратору, чтобы получить помощь."
        )
        kb.button(text="Написать администратору", url=url)
    else:
        text = "Связь с администратором пока не настроена. Попробуйте позже."
    kb.button(
        text="Назад в корзину" if checkout else "Главное меню",
        callback_data="nav:cart" if checkout else "nav:home",
    )
    kb.adjust(1)
    return text, kb.as_markup()


async def edit(query: CallbackQuery, text: str, kb: InlineKeyboardMarkup) -> None:
    if not isinstance(query.message, Message):
        return
    try:
        await query.message.edit_text(text, reply_markup=kb)
    except TelegramBadRequest as exc:
        if "message is not modified" not in str(exc).lower():
            raise


def request_text(order: dict) -> str:
    text = [f"Заявка №{order['id']} — {STATUSES[order['status']]}", ""]
    for item in order["items"]:
        text.append(f"{item['name'][:85]} × {item['quantity']} — ${item['usd']}")
    text.extend(["", f"Итого: {order['rub']} ₽ (${order['usd']})",
                 "Это заявка, а не подтверждение оплаты или выдачи."])
    return "\n".join(text)


def request_screen(order: dict, settings: Settings):
    kb = InlineKeyboardBuilder()
    url = admin_contact_url(settings.support_username)
    text = request_text(order)
    if url and order["status"] in {"new", "accepted"}:
        text += "\n\nНапишите администратору и укажите номер заявки."
        kb.button(text="Написать администратору", url=url)
    kb.button(text="Мои заявки", callback_data="orders:0")
    kb.button(text="Главное меню", callback_data="nav:home")
    kb.adjust(1)
    return text, kb.as_markup()


@router.message(CommandStart())
async def start(message: Message, shop: Shop) -> None:
    if message.from_user:
        shop.store.register(message.from_user.id, message.from_user.username)
    await message.answer(WELCOME, reply_markup=menu())


@router.message(Command("myid"))
async def myid(message: Message) -> None:
    if message.from_user:
        await message.answer(f"Ваш Telegram ID: {message.from_user.id}")


async def catalog_screen(query: CallbackQuery, shop: Shop, page: int):
    if shop.paused():
        raise StoreError("Магазин временно закрыт.")
    async with shop.client() as client:
        products = list((await shop.catalog(client)).values())
    page = min(max(0, page), max(0, (len(products) - 1) // PAGE))
    kb = InlineKeyboardBuilder()
    for p in products[page * PAGE:(page + 1) * PAGE]:
        label = shop.label(shop.price(p.price, 1))
        kb.button(text=f"{p.name[:42]} — {label}"[:120], callback_data=f"product:{p.id}")
    if page:
        kb.button(text="Предыдущая страница", callback_data=f"catalog:{page-1}")
    if (page + 1) * PAGE < len(products):
        kb.button(text="Следующая страница", callback_data=f"catalog:{page+1}")
    kb.button(text="Корзина", callback_data="nav:cart")
    kb.button(text="Главное меню", callback_data="nav:home")
    kb.adjust(1)
    text = "Каталог ChatGPT\n\nВыберите товар. Цены указаны за единицу."
    if not products:
        text = "Сейчас доступных товаров нет."
    await edit(query, text, kb.as_markup())


async def product_screen(query: CallbackQuery, shop: Shop, pid: int):
    if shop.paused():
        raise StoreError("Магазин временно закрыт.")
    async with shop.client() as client:
        p = await shop.detail(client, pid)
    revision, items = shop.store.cart(query.from_user.id)
    qty = items.get(pid, 0)
    text = (
        f"{p.name}\n\n{p.description}\n\n"
        f"Цена за единицу: {shop.label(shop.price(p.price, 1))}\n"
        f"Доступно: {p.stock}\nКоличество: от {p.minimum} до {p.maximum}\n"
        f"В корзине: {qty}\n\nИтоговая цена уточняется при оформлении."
    )
    kb = InlineKeyboardBuilder()
    if not qty:
        kb.button(text="В корзину", callback_data=f"set:{pid}:{p.minimum}:{revision}")
    else:
        if qty < p.maximum:
            kb.button(text="+1", callback_data=f"set:{pid}:{qty+1}:{revision}")
        if qty > p.minimum:
            kb.button(text="−1", callback_data=f"set:{pid}:{qty-1}:{revision}")
        kb.button(text="Убрать", callback_data=f"set:{pid}:0:{revision}")
    kb.button(text="Корзина", callback_data="nav:cart")
    kb.button(text="Назад в каталог", callback_data="catalog:0")
    kb.adjust(1)
    await edit(query, text, kb.as_markup())


async def cart_screen(query: CallbackQuery, shop: Shop):
    revision, items = shop.store.cart(query.from_user.id)
    kb = InlineKeyboardBuilder()
    text = ["Корзина", ""]
    if not items:
        text.append("Корзина пуста.")
    else:
        catalog: dict[int, Product] = {}
        available = True
        try:
            async with shop.client() as client:
                catalog = await shop.catalog(client)
            shop.rate()
        except (PallasError, StoreError):
            available = False
        supplier_available = available
        total = Decimal("0")
        for pid, qty in items.items():
            p = catalog.get(pid) if supplier_available else None
            if not p:
                text.append(f"Товар #{pid} × {qty} — наличие не подтверждено")
                available = False
            else:
                amount = shop.price(p.price * qty, qty)
                total += amount
                text.append(f"{p.name[:80]} × {qty} — {shop.label(amount)}")
                if not p.minimum <= qty <= p.maximum:
                    available = False
                if qty > p.minimum:
                    kb.button(text=f"−1: {p.name[:32]}",
                              callback_data=f"set:{pid}:{qty-1}:{revision}")
                if qty < p.maximum:
                    kb.button(text=f"+1: {p.name[:32]}",
                              callback_data=f"set:{pid}:{qty+1}:{revision}")
            kb.button(text=f"Удалить #{pid}", callback_data=f"set:{pid}:0:{revision}")
        if available:
            text.append(f"\nПредварительно: {shop.label(total)}")
            if not shop.paused():
                kb.button(text="Оформить заказ", callback_data=f"checkout:{revision}")
        else:
            text.append("\nПроверьте наличие или удалите недоступные позиции.")
    kb.button(text="Каталог", callback_data="catalog:0")
    kb.button(text="Главное меню", callback_data="nav:home")
    kb.adjust(1)
    await edit(query, "\n".join(text), kb.as_markup())


async def checkout(query: CallbackQuery, shop: Shop, settings: Settings, revision: int):
    user = query.from_user
    old = shop.store.existing_request(user.id, revision)
    if old:
        await edit(query, *request_screen(old, settings))
        return
    current, items = shop.store.cart(user.id)
    if current != revision or not items:
        raise StoreError("Корзина изменилась. Откройте её снова.")
    if shop.paused():
        raise StoreError("Магазин временно закрыт.")
    if not admin_contact_url(settings.support_username):
        raise StoreError("Контакт администратора не настроен.")
    async with shop.client() as client:
        lines, usd, rub = await shop.quote_cart(client, items)
    order, created = shop.store.create_request(user.id, revision, lines, usd, rub)
    await edit(query, *request_screen(order, settings))
    if created:
        username = f"@{user.username}" if user.username else "без username"
        notice = f"Новая заявка\nПокупатель: {username} (ID {user.id})\n\n"
        for admin in settings.admin_ids:
            try:
                await query.bot.send_message(admin, notice + request_text(order))
            except TelegramAPIError:
                # The request is durable and visible in admin. Don't claim delivery.
                continue


async def orders_screen(query: CallbackQuery, shop: Shop, page: int):
    rows = shop.store.requests(query.from_user.id, PAGE + 1, max(0, page) * PAGE)
    kb = InlineKeyboardBuilder()
    for order in rows[:PAGE]:
        kb.button(text=f"№{order['id']} — {STATUSES[order['status']]}",
                  callback_data=f"order:{order['id']}")
    if page:
        kb.button(text="Назад", callback_data=f"orders:{page-1}")
    if len(rows) > PAGE:
        kb.button(text="Далее", callback_data=f"orders:{page+1}")
    kb.button(text="Главное меню", callback_data="nav:home")
    kb.adjust(1)
    await edit(query, "Мои заявки" if rows else "У вас пока нет заявок.", kb.as_markup())


@router.callback_query()
async def navigate(query: CallbackQuery, shop: Shop, settings: Settings) -> None:
    await query.answer()
    parts = (query.data or "").split(":")
    action = parts[0]
    try:
        if parts == ["nav", "home"]:
            await edit(query, WELCOME, menu())
        elif parts == ["nav", "support"]:
            await edit(query, *contact_screen(settings.support_username))
        elif parts == ["nav", "cart"]:
            await cart_screen(query, shop)
        elif action == "catalog" and len(parts) == 2:
            await catalog_screen(query, shop, int(parts[1]))
        elif action == "product" and len(parts) == 2:
            await product_screen(query, shop, int(parts[1]))
        elif action == "set" and len(parts) == 4:
            pid, qty, revision = map(int, parts[1:])
            if qty:
                if shop.paused():
                    raise StoreError("Магазин временно закрыт.")
                async with shop.client() as client:
                    p = await shop.detail(client, pid)
                if not p.minimum <= qty <= p.maximum:
                    raise StoreError("Недопустимое количество.")
            shop.store.change_cart(query.from_user.id, query.from_user.username,
                                   revision, pid, qty)
            await cart_screen(query, shop)
        elif action == "checkout" and len(parts) == 2:
            if parts[1] == "contact":
                await edit(query, *contact_screen(settings.support_username, checkout=True))
            else:
                await checkout(query, shop, settings, int(parts[1]))
        elif action == "orders" and len(parts) == 2:
            await orders_screen(query, shop, max(0, min(int(parts[1]), 100000)))
        elif action == "order" and len(parts) == 2:
            order = shop.store.get_request(int(parts[1]))
            if not order or order["user_id"] != query.from_user.id:
                raise StoreError("Заявка не найдена.")
            await edit(query, *request_screen(order, settings))
        else:
            await edit(query, WELCOME, menu())
    except StoreError as exc:
        await edit(query, str(exc), menu())
    except (PallasError, ValueError):
        await edit(query, "Раздел временно недоступен. Попробуйте позже.", menu())
