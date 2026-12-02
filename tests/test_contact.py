import pytest

from clio.bot.contact import admin_contact_url
from clio.bot.routes import contact_screen


@pytest.mark.parametrize("username", ["@example_admin", "example_admin", " @example_admin "])
def test_contact_url(username):
    assert admin_contact_url(username) == "https://t.me/example_admin"


@pytest.mark.parametrize("username", [None, "", "https://evil.example", "admin?text=x", "@"])
def test_invalid_contact(username):
    assert admin_contact_url(username) is None


def test_checkout_contact_only():
    text, keyboard = contact_screen("@example_admin", checkout=True)
    assert "Оплата в боте пока недоступна" in text
    assert keyboard.inline_keyboard[0][0].url == "https://t.me/example_admin"
    assert keyboard.inline_keyboard[1][0].callback_data == "nav:cart"


def test_unconfigured_contact_has_no_external_link():
    text, keyboard = contact_screen(None)
    assert "не настроена" in text
    assert all(not button.url for row in keyboard.inline_keyboard for button in row)
