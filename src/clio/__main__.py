import asyncio
import logging

from aiogram import Bot, Dispatcher

from clio.admin.routes import router as admin_router
from clio.application.shop import Shop
from clio.bot.routes import router
from clio.config import Settings
from clio.infrastructure.store import Store


async def main() -> None:
    logging.basicConfig(level=logging.INFO)
    settings = Settings()
    if not settings.bot_token or not settings.bot_token.get_secret_value().strip():
        raise SystemExit("Set BOT_TOKEN in .env")
    shop = Shop(settings, Store(settings.database_path))
    dp = Dispatcher(disable_fsm=True)
    dp.include_router(admin_router)
    dp.include_router(router)
    async with Bot(token=settings.bot_token.get_secret_value()) as bot:
        await dp.start_polling(bot, settings=settings, shop=shop)


if __name__ == "__main__":
    asyncio.run(main())
