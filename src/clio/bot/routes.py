from aiogram import F, Router
from aiogram.filters import CommandStart
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder

from clio.bot.contact import admin_contact_url
from clio.config import Settings

router = Router()
SECTIONS = {
    "catalog": "Каталог",
    "cart": "Корзина",
    "profile": "Профиль",
    "orders": "Мои покупки",
    "support": "Поддержка",
}
WELCOME = "Добро пожаловать в Clio, Please!"


def menu() -> InlineKeyboardMarkup:
    keyboard = InlineKeyboardBuilder()
    for key, label in SECTIONS.items():
        keyboard.button(text=label, callback_data=f"nav:{key}")
    keyboard.adjust(2)
    return keyboard.as_markup()


def contact_screen(
    username: str | None, *, checkout: bool = False
) -> tuple[str, InlineKeyboardMarkup]:
    keyboard = InlineKeyboardBuilder()
    url = admin_contact_url(username)
    if url:
        text = (
            "Оформление заказа\n\n"
            "Оплата в боте пока недоступна. Напишите администратору, "
            "чтобы уточнить детали заказа."
            if checkout
            else "Поддержка\n\nНапишите администратору, чтобы получить помощь."
        )
        keyboard.button(text="Написать администратору", url=url)
    else:
        text = "Связь с администратором пока не настроена. Попробуйте позже."
    keyboard.button(
        text="Назад в корзину" if checkout else "Главное меню",
        callback_data="nav:cart" if checkout else "nav:home",
    )
    keyboard.adjust(1)
    return text, keyboard.as_markup()


@router.message(CommandStart())
async def start(message: Message) -> None:
    await message.answer(WELCOME, reply_markup=menu())


@router.callback_query(F.data == "nav:home")
async def home(query: CallbackQuery) -> None:
    await query.answer()
    if isinstance(query.message, Message):
        await query.message.edit_text(WELCOME, reply_markup=menu())


@router.callback_query(F.data == "checkout:contact")
async def checkout_contact(query: CallbackQuery, settings: Settings) -> None:
    await query.answer()
    if isinstance(query.message, Message):
        text, keyboard = contact_screen(settings.support_username, checkout=True)
        await query.message.edit_text(text, reply_markup=keyboard)


@router.callback_query(F.data == "nav:support")
async def support(query: CallbackQuery, settings: Settings) -> None:
    await query.answer()
    if isinstance(query.message, Message):
        text, keyboard = contact_screen(settings.support_username)
        await query.message.edit_text(text, reply_markup=keyboard)


@router.callback_query(F.data.startswith("nav:"))
async def section(query: CallbackQuery) -> None:
    key = (query.data or "").removeprefix("nav:")
    if key not in SECTIONS:
        await query.answer("Раздел не найден")
        return
    await query.answer()
    keyboard = InlineKeyboardBuilder()
    if key == "cart":
        # Preview of the contact handoff until the real cart is implemented.
        text = "Корзина пока недоступна. Можно уточнить детали у администратора."
        keyboard.button(text="Оформить заказ", callback_data="checkout:contact")
    else:
        text = f"{SECTIONS[key]}\nРаздел пока недоступен."
    keyboard.button(text="Главное меню", callback_data="nav:home")
    keyboard.adjust(1)
    if isinstance(query.message, Message):
        await query.message.edit_text(text, reply_markup=keyboard.as_markup())
