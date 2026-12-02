# Architecture and roadmap

## Scope
Native Telegram chat with inline callbacks, editable messages, plain navigation before branding. Sell authorized digital licenses, subscriptions, vouchers and services. No credential trading or collection of customer passwords.

## Layers
bot: transport, callbacks, FSM, localized text; application: orchestration and transaction boundaries; domain: pricing, order rules and inventory invariants; infrastructure: persistence and payment/delivery adapters; admin: role-checked operations.

## Customer flows
Start -> category -> product -> quantity -> cart or checkout -> invoice -> verified payment -> delivery -> order history/support. Back/home navigation and pagination. Product card includes localized title, description, price, availability, warranty and delivery terms.

## Data model (planned)
users, roles, categories, products, product_translations, stock_units, carts, cart_items, orders, order_items, payments, reservations, fulfillment_jobs, support_tickets, audit_events, promotions. Snapshot price and terms in order_items. Unique Telegram user and payment IDs. Integer XTR amounts for digital checkout. No mutable balance as source of truth; if credits are introduced later, review Telegram policy and use an append-only ledger.

## Transaction rules
Reserve inventory with row locking and expiration. Verify pre-checkout owner, currency, amount and stock; deduplicate successful_payment by charge ID. Commit paid state and outbox job atomically; retry fulfillment idempotently. Handle late payment with reconciliation/refund, never silently drop it. Never issue a product before payment. Restrict admin by immutable user ID and role, audit actions, encrypt sensitive license inventory, avoid logging secrets, backups and recovery tests.

## Milestones
1. Scaffold and native navigation (initial implementation).
2. PostgreSQL schema, Alembic migrations, catalog and admin CRUD.
3. Cart, quantities, discounts, stock reservations.
4. Telegram Stars invoices, reconciliation and refund support for digital goods; no live payment integration yet.
5. Authorized license delivery, support, order history, localization.
6. Integration/concurrency tests, rate limits, monitoring, backup restore, deployment.
7. Optional referral program and scoped reseller API after core stability.

## Acceptance
Duplicate payments and repeated callbacks cannot double-charge or double-deliver; concurrent checkout cannot oversell; expired reservations released; unauthorized admin actions denied; refunds audited; no real secrets committed.
