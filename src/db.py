"""База даних: таблиці з ERD (ЛР №2) і демонстраційні дані."""
import sqlite3
from contextlib import contextmanager

SCHEMA = """
CREATE TABLE IF NOT EXISTS dormitories (
    id      INTEGER PRIMARY KEY,
    name    TEXT NOT NULL,
    address TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS rooms (
    id           INTEGER PRIMARY KEY,
    dormitory_id INTEGER NOT NULL REFERENCES dormitories (id) ON DELETE CASCADE,  -- композиція
    number       TEXT NOT NULL,
    floor        INTEGER NOT NULL,
    capacity     INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS residents (
    id      INTEGER PRIMARY KEY,
    room_id INTEGER REFERENCES rooms (id),                    -- 0..1: NULL, якщо мешканець виселився
    name    TEXT NOT NULL,
    phone   TEXT NOT NULL UNIQUE
);
CREATE TABLE IF NOT EXISTS security_guards (
    id           INTEGER PRIMARY KEY,
    dormitory_id INTEGER NOT NULL REFERENCES dormitories (id),
    name         TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS guests (
    id              INTEGER PRIMARY KEY,
    name            TEXT NOT NULL,
    phone           TEXT NOT NULL,
    document_number TEXT NOT NULL UNIQUE
);
CREATE TABLE IF NOT EXISTS guest_passes (
    id             INTEGER PRIMARY KEY,
    resident_id    INTEGER NOT NULL REFERENCES residents (id),  -- рівно 1 мешканець
    guest_id       INTEGER NOT NULL REFERENCES guests (id),     -- рівно 1 гість
    checked_in_by  INTEGER REFERENCES security_guards (id),     -- 0..1
    checked_out_by INTEGER REFERENCES security_guards (id),     -- 0..1
    visit_date     TEXT NOT NULL,
    pass_code      TEXT NOT NULL,
    created_at     TEXT NOT NULL,
    checked_in_at  TEXT,
    checked_out_at TEXT,
    status         TEXT NOT NULL
        CHECK (status IN ('Issued', 'CheckedIn', 'CheckedOut', 'Cancelled', 'Expired')),
    UNIQUE (visit_date, pass_code),
    CHECK (status NOT IN ('CheckedIn', 'CheckedOut') OR checked_in_at IS NOT NULL)
);
CREATE TABLE IF NOT EXISTS sms_outbox (
    id         INTEGER PRIMARY KEY,
    phone      TEXT NOT NULL,
    message    TEXT NOT NULL,
    created_at TEXT NOT NULL,
    sent_at    TEXT                                           -- NULL, доки SMS не надіслано
);
"""

# Вигадані дані: мешканець 3 виселився, тому кімнати в нього немає.
DEMO_DATA = """
INSERT INTO dormitories VALUES (1, 'Гуртожиток №1', 'вул. Прикладна, 1');
INSERT INTO rooms VALUES (1, 1, '101', 1, 3), (2, 1, '214', 2, 2);
INSERT INTO residents VALUES
    (1, 1, 'Анна Демченко', '+380000000001'),
    (2, 2, 'Петро Зразковий', '+380000000002'),
    (3, NULL, 'Ірина Колишня', '+380000000003');
INSERT INTO security_guards VALUES (1, 1, 'Охоронець Перший');
"""


def connect(path):
    """Відкриває базу. Таблиці створює create()."""
    db = sqlite3.connect(path, isolation_level=None)  # транзакції починаємо самі, див. transaction()
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")  # без цього SQLite не перевіряє зовнішні ключі
    return db


def create(path):
    """Створює таблиці, а в порожню базу додає демонстраційні дані."""
    db = connect(path)
    db.executescript(SCHEMA)
    if db.execute("SELECT count(*) FROM dormitories").fetchone()[0] == 0:
        db.executescript("BEGIN;" + DEMO_DATA + "COMMIT;")
    db.close()


@contextmanager
def transaction(db):
    """Зберігається або все, або нічого.

    BEGIN IMMEDIATE одразу блокує запис для інших: другий одночасний запит чекає,
    а не рахує активні перепустки за старими даними (BR-1).
    """
    db.execute("BEGIN IMMEDIATE")
    try:
        yield
    except BaseException:
        db.execute("ROLLBACK")
        raise
    db.execute("COMMIT")
