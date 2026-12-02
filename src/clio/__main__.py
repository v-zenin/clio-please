import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.fsm.storage.redis import RedisStorage

from clio.bot.routes import router
from clio.config import Settings


async def main() -> None:
    logging.basicConfig(level=logging.INFO)
    settings = Settings()
    dp = Dispatcher(storage=RedisStorage.from_url(settings.redis_url))
    dp.include_router(router)
    async with Bot(token=settings.bot_token.get_secret_value()) as bot:
        await dp.start_polling(bot, settings=settings)


if __name__ == "__main__":
    asyncio.run(main())
