from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import Message

from clio.application.shop import Shop
from clio.bot.routes import request_text
from clio.config import Settings
from clio.infrastructure.pallas import PallasError
from clio.infrastructure.store import STATUSES, StoreError

router = Router()
router.message.filter(F.chat.type == "private")


@router.message(Command("admin", "orders", "order", "status", "pause", "resume", "rate", "balance"))
async def admin(message: Message, settings: Settings, shop: Shop):
    if not message.from_user or message.from_user.id not in settings.admin_ids:
        return
    parts = (message.text or "").split()
    command = parts[0].split("@")[0]
    actor = f"telegram:{message.from_user.id}"
    try:
        if command == "/admin":
            stats = shop.store.stats()
            counts = "\n".join(f"{STATUSES[k]}: {v}" for k, v in stats["requests"].items())
            text = (
                f"Управление магазином\nПользователи: {stats['users']}\n{counts}\n"
                f"Магазин: {'закрыт' if shop.paused() else 'открыт'}\n\n"
                "/orders — последние заявки\n/order ID — детали заявки\n"
                "/status ID accepted|completed|cancelled — изменить статус\n"
                "/pause — закрыть магазин\n/resume — открыть\n"
                "/rate 90.00 — курс RUB/USD\n/balance — баланс поставщика"
            )
        elif command == "/orders":
            rows = shop.store.requests()
            text = "\n".join(
                f"№{r['id']} · {STATUSES[r['status']]} · {r['rub']} ₽" for r in rows
            ) or "Заявок пока нет."
        elif command == "/order" and len(parts) == 2:
            row = shop.store.get_request(int(parts[1]))
            if not row:
                raise StoreError("Заявка не найдена.")
            text = f"Клиент: {row['user_id']} @{row['username'] or '—'}\n" + request_text(row)
        elif command == "/status" and len(parts) == 3:
            shop.store.set_status(int(parts[1]), parts[2], actor)
            text = "Статус изменён."
        elif command in {"/pause", "/resume"}:
            shop.store.set("paused", "1" if command == "/pause" else "0", actor)
            text = "Магазин закрыт." if command == "/pause" else "Магазин открыт."
        elif command == "/rate" and len(parts) == 2:
            shop.store.set("rate", parts[1], actor)
            text = "Курс обновлён."
        elif command == "/balance":
            async with shop.client() as client:
                balance = await client.balance()
            text = f"Баланс поставщика: {str(balance)[:500]}"
        else:
            text = "Неверная команда. Используйте /admin."
    except StoreError as exc:
        text = str(exc)
    except (PallasError, ValueError):
        text = "Не удалось выполнить команду."
    await message.answer(text)
