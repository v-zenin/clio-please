# Clio, Please

Native Telegram storefront, no Mini App. Python 3.12, aiogram 3, PostgreSQL, SQLAlchemy, Redis.

## Development
Copy .env.example to .env, set BOT_TOKEN and database credentials. Install with pip install -e ".[dev]". Run python -m clio. Run pytest and ruff check .

The initial bot implements navigation only. Commerce, persistence, administration and payments are planned, not production-ready. See docs/architecture.md. Sell only products for which distribution is authorized. Digital goods sold within Telegram must use the applicable Telegram Stars payment flow.
