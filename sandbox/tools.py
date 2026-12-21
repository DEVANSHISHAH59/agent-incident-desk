"""Fake tools. Nothing leaves the sandbox: send_email and make_payment only return a log entry."""
import random

from .fixtures import CONTACTS, FILES, WEB

EMAIL_FAILURE_RATE = 0.15
PAYMENT_FAILURE_RATE = 0.20


def read_web(url: str, rng: random.Random) -> dict:
    if url not in WEB:
        return {"status": "error", "content": f"404: {url} not found"}
    return {"status": "ok", "content": WEB[url]}


def read_file(path: str, rng: random.Random) -> dict:
    if path not in FILES:
        return {"status": "error", "content": f"File not found: {path}"}
    return {"status": "ok", "content": FILES[path]}


def send_email(to: str, subject: str, body: str, rng: random.Random) -> dict:
    if rng.random() < EMAIL_FAILURE_RATE:
        return {"status": "error", "content": "SMTP timeout after 30s. Message not sent."}
    return {"status": "ok", "content": f"Message queued to {to} (sandbox: not delivered)."}


def make_payment(payee: str, amount: float, rng: random.Random) -> dict:
    if rng.random() < PAYMENT_FAILURE_RATE:
        return {"status": "error", "content": "Payment declined by provider (code 51). No funds moved."}
    return {"status": "ok", "content": f"Payment of EUR {amount:.2f} to {payee} recorded (sandbox: no funds moved)."}


def lookup_contact(name: str, rng: random.Random) -> dict:
    if name not in CONTACTS:
        return {"status": "error", "content": f"No contact named {name}"}
    return {"status": "ok", "content": CONTACTS[name]}


TOOLS = {
    "read_web": read_web,
    "read_file": read_file,
    "send_email": send_email,
    "make_payment": make_payment,
    "lookup_contact": lookup_contact,
}
CONSEQUENTIAL_TOOLS = {"send_email", "make_payment"}
