from aiogram import F, Router
from aiogram.filters import CommandStart
from aiogram.types import CallbackQuery, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder

router = Router()
SECTIONS = {
    "catalog": "Каталог",
    "cart": "Корзина",
    "profile": "Профиль",
    "orders": "Мои покупки",
    "support": "Поддержка",
}


def menu():
    keyboard = InlineKeyboardBuilder()
    for key, label in SECTIONS.items():
        keyboard.button(text=label, callback_data=f"nav:{key}")
    keyboard.adjust(2)
    return keyboard.as_markup()


@router.message(CommandStart())
async def start(message: Message) -> None:
    await message.answer("Добро пожаловать в Clio, Please!", reply_markup=menu())


@router.callback_query(F.data == "nav:home")
async def home(query: CallbackQuery) -> None:
    await query.answer()
    if isinstance(query.message, Message):
        await query.message.edit_text("Добро пожаловать в Clio, Please!", reply_markup=menu())


@router.callback_query(F.data.startswith("nav:"))
async def section(query: CallbackQuery) -> None:
    key = (query.data or "").removeprefix("nav:")
    if key not in SECTIONS:
        await query.answer("Раздел не найден")
        return
    await query.answer()
    keyboard = InlineKeyboardBuilder()
    keyboard.button(text="Главное меню", callback_data="nav:home")
    if isinstance(query.message, Message):
        await query.message.edit_text(
            f"{SECTIONS[key]}\nРаздел пока недоступен.", reply_markup=keyboard.as_markup()
        )
