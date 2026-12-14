"""Бізнес-правила GuestPass. Про HTTP цей файл нічого не знає."""
import re
import secrets
from datetime import date, datetime, time, timedelta

from db import transaction

MAX_ACTIVE_PASSES = 2          # BR-1
MAX_DAYS_AHEAD = 7             # BR-2
LAST_CHECK_IN = time(22, 0)    # BR-3

CLOSING_TIME = "after(closing time)"
END_OF_VISIT_DATE = "after(end of visit date)"

# Машина станів GuestPass (ЛР №3): (стан, подія) -> наступний стан.
TRANSITIONS = {
    ("Issued", "checkIn"): "CheckedIn",             # умову [дата, години, документ] перевіряє UC3
    ("Issued", "cancel"): "Cancelled",
    ("Issued", CLOSING_TIME): "Issued",             # ignore
    ("Issued", END_OF_VISIT_DATE): "Expired",
    ("CheckedIn", "checkOut"): "CheckedOut",
    ("CheckedIn", CLOSING_TIME): "CheckedIn",       # F1: гість ще всередині, стан не змінюється
    ("CheckedIn", END_OF_VISIT_DATE): "CheckedIn",  # F4: ignore
}


class Refused(Exception):
    """Очікувана відмова: повідомлення для користувача і подробиці для відповіді API."""

    def __init__(self, message, **details):
        super().__init__(message)
        self.details = details


class InvalidData(Refused):
    """Розширення 1a і 2a."""


class NotAllowed(Refused):
    """Дію зараз заборонено: розширення 3a або клітинка reject у таблиці станів."""


class NotResident(Refused):
    """Не виконано передумову UC1: такого мешканця немає або він не має кімнати."""


def next_state(state, event):
    """Єдине місце, яке вирішує, чи дозволена подія в цьому стані."""
    if (state, event) not in TRANSITIONS:
        raise NotAllowed(f"Подія {event} недозволена, коли перепустка в стані {state}.")
    return TRANSITIONS[(state, event)]


def request_guest_pass(db, resident_id, name, phone, document_number, visit_date, now=None):
    """UC1 Request Guest Pass."""
    now = now or datetime.now()
    name, phone, document_number = check_guest(name, phone, document_number)  # розширення 1a
    visit_date = check_visit_date(visit_date, now)                            # крок 2

    with transaction(db):
        resident = db.execute("SELECT * FROM residents WHERE id = ?", (resident_id,)).fetchone()
        if resident is None or resident["room_id"] is None:
            raise NotResident("Перепустку може замовити лише мешканець, заселений у кімнату.")

        expire_old_passes(db, resident_id, now)                               # BR-4
        active = active_passes(db, resident_id)                               # крок 3
        if len(active) >= MAX_ACTIVE_PASSES:                                  # розширення 3a
            raise NotAllowed("У вас уже є 2 активні перепустки. Нову можна замовити, "
                             "коли одна з них стане неактивною.", activePasses=active)

        guest_id = save_guest(db, name, phone, document_number)               # крок 4
        pass_code = new_pass_code(db, visit_date)
        pass_id = db.execute(                                                 # крок 5
            "INSERT INTO guest_passes (resident_id, guest_id, visit_date, pass_code, created_at, status)"
            " VALUES (?, ?, ?, ?, ?, 'Issued')",
            (resident_id, guest_id, visit_date.isoformat(), pass_code, timestamp(now))).lastrowid
        db.execute(                                                           # кроки 6 і 6a, ADR-001
            "INSERT INTO sms_outbox (phone, message, created_at) VALUES (?, ?, ?)",
            (phone, f"Код перепустки: {pass_code}. Дата візиту: {visit_date}. "
                    "Візьміть із собою документ.", timestamp(now)))
        return get_guest_pass(db, pass_id)                                    # крок 7


def check_guest(name, phone, document_number):
    """Розширення 1a: повертає очищені дані гостя або називає неправильне поле."""
    name = " ".join(text(name).split())
    phone = re.sub(r"[\s()-]", "", text(phone))
    document_number = re.sub(r"\s", "", text(document_number)).upper()
    if not name:
        raise InvalidData("Вкажіть ім'я гостя.", field="name")
    if not re.fullmatch(r"\+[0-9]{10,15}", phone):
        raise InvalidData("Вкажіть телефон гостя у форматі +380XXXXXXXXX.", field="phone")
    if not re.fullmatch(r"[A-ZА-ЯІЇЄҐ0-9]{6,12}", document_number):
        raise InvalidData("Вкажіть номер документа гостя: від 6 до 12 літер і цифр.",
                          field="documentNumber")
    return name, phone, document_number


def check_visit_date(value, now):
    """BR-2, розширення 2a: сьогодні (до 22:00) або не далі ніж за 7 днів наперед."""
    first = now.date() if now.time() < LAST_CHECK_IN else now.date() + timedelta(days=1)
    last = now.date() + timedelta(days=MAX_DAYS_AHEAD)
    try:
        visit_date = date.fromisoformat(text(value))
    except ValueError:
        visit_date = None
    if visit_date is None or not first <= visit_date <= last:
        raise InvalidData(f"Оберіть дату візиту від {first} до {last}.", field="visitDate",
                          allowedDates={"from": first.isoformat(), "to": last.isoformat()})
    return visit_date


def expire_old_passes(db, resident_id, now):
    """BR-4: для перепусток із минулою датою настала подія after(end of visit date)."""
    old = db.execute(
        "SELECT id, status FROM guest_passes"
        " WHERE resident_id = ? AND status IN ('Issued', 'CheckedIn') AND visit_date < ?",
        (resident_id, now.date().isoformat())).fetchall()
    for row in old:
        db.execute("UPDATE guest_passes SET status = ? WHERE id = ?",
                   (next_state(row["status"], END_OF_VISIT_DATE), row["id"]))


def active_passes(db, resident_id):
    """/activePasses: перепустки мешканця в стані Issued або CheckedIn."""
    rows = db.execute("SELECT id FROM guest_passes"
                      " WHERE resident_id = ? AND status IN ('Issued', 'CheckedIn') ORDER BY id",
                      (resident_id,)).fetchall()
    return [get_guest_pass(db, row["id"]) for row in rows]


def save_guest(db, name, phone, document_number):
    """Знаходить гостя за номером документа й оновлює дані або реєструє нового."""
    db.execute("INSERT INTO guests (name, phone, document_number) VALUES (?, ?, ?)"
               " ON CONFLICT (document_number) DO UPDATE SET name = excluded.name, phone = excluded.phone",
               (name, phone, document_number))
    return db.execute("SELECT id FROM guests WHERE document_number = ?",
                      (document_number,)).fetchone()["id"]


def new_pass_code(db, visit_date):
    """Випадковий 6-значний код, якого ще немає на цю дату візиту."""
    while True:
        code = f"{secrets.randbelow(1_000_000):06}"
        if db.execute("SELECT 1 FROM guest_passes WHERE visit_date = ? AND pass_code = ?",
                      (visit_date.isoformat(), code)).fetchone() is None:
            return code


def get_guest_pass(db, pass_id):
    """Перепустка разом із гостем; назви полів — з діаграми класів. None, якщо її немає."""
    row = db.execute("SELECT p.*, g.name, g.phone, g.document_number FROM guest_passes p"
                     " JOIN guests g ON g.id = p.guest_id WHERE p.id = ?", (pass_id,)).fetchone()
    if row is None:
        return None
    return {
        "id": row["id"],
        "residentId": row["resident_id"],
        "guest": {"name": row["name"], "phone": row["phone"],
                  "documentNumber": row["document_number"]},
        "visitDate": row["visit_date"],
        "passCode": row["pass_code"],
        "createdAt": row["created_at"],
        "checkedInAt": row["checked_in_at"],
        "checkedOutAt": row["checked_out_at"],
        "status": row["status"],
    }


def text(value):
    return value if isinstance(value, str) else ""


def timestamp(moment):
    return moment.isoformat(timespec="seconds")
