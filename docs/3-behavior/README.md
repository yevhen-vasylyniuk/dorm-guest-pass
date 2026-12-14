# ЛР №3 — Поведінка

## Діаграма послідовності: UC1 Request Guest Pass

```mermaid
sequenceDiagram
    actor Resident
    participant Web as Web App
    participant API
    participant DB as Database
    participant SMS as SMS Service

    Resident->>Web: request pass(name, phone, document number, visit date)
    Web->>API: POST /guest-passes
    alt a field is wrong (1a) or the visit date is not allowed (2a)
        API-->>Web: 400 Bad Request, with the wrong field or the allowed dates
        Web-->>Resident: shows what to correct
    else the data is correct
        API->>DB: set the resident's unused passes from past days to Expired
        API->>DB: read the resident's active passes
        DB-->>API: rows
        alt the resident already has 2 active passes (3a)
            API-->>Web: 409 Conflict, with the active passes
            Web-->>Resident: shows the active passes
        else fewer than 2 active passes
            API->>DB: save the guest, the guest pass (Issued) and the SMS
            DB-->>API: saved
            API-->>Web: 201 Created, with the guest pass
            Web-->>Resident: shows the pass, its pass code and status
        end
    end
    Note over API,SMS: later, outside this request
    API-)SMS: send the pass code to the guest
```

**Як діаграма відповідає варіанту використання:**

| UC1 | На діаграмі |
|---|---|
| крок 1: мешканець вводить дані й замовляє перепустку | `request pass`, `POST /guest-passes` |
| крок 2: перевірка дати; розширення 1a і 2a | перша гілка зовнішнього `alt`: 400 Bad Request. Для цієї перевірки база не потрібна |
| крок 3: перевірка ліміту (BR-1) | спочатку невикористані перепустки з минулою датою стають Expired (BR-4), потім читання активних перепусток із Database |
| розширення 3a: уже є 2 активні перепустки | перша гілка внутрішнього `alt`: 409 Conflict з активними перепустками |
| кроки 4–5: знайти або зареєструвати гостя, зберегти перепустку | один запис у Database: гість, перепустка зі статусом Issued і SMS |
| крок 6 і розширення 6a: SMS гостю, навіть якщо сервіс зараз недоступний | SMS збережено разом із перепусткою, а надсилається пізніше, асинхронно (`-)`) |
| крок 7: показати перепустку | 201 Created і відповідь мешканцю |

Мешканець бачить перепустку (крок 7), не чекаючи на SMS Service (крок 6). Завершення старих перепусток, читання активних і збереження нової виконуються в одній транзакції, інакше два одночасні запити могли б створити третю активну перепустку.

## Машина станів: GuestPass

```mermaid
stateDiagram-v2
    direction LR
    [*] --> Issued : request / send pass code to guest
    Issued --> CheckedIn : checkIn [today is the visit date, visiting hours, document matches] / save check-in time
    Issued --> Cancelled : cancel / notify guest
    Issued --> Expired : after(end of visit date)
    CheckedIn --> CheckedIn : after(closing time) / remind guard and resident
    CheckedIn --> CheckedOut : checkOut / save check-out time
    CheckedOut --> [*]
    Cancelled --> [*]
    Expired --> [*]
```

Стани — ті самі п'ять значень `GuestPassStatus` з ЛР №2.

- **visiting hours** — з 08:00 до 22:00 (BR-3); **closing time** — 23:00 у день візиту (BR-6); **end of visit date** — кінець дня візиту (BR-4).
- **Умова `checkIn`** складається з трьох правил: сьогодні день візиту (BR-2), зараз години відвідування (BR-3), номер документа збігається (BR-7). Якщо хоча б одне не виконано, перепустка лишається Issued.
- **Перша стрілка не має умови:** перевірки UC1 відбуваються до того, як перепустка з'явиться. Якщо вони не пройшли, перепустки немає, тож немає і стану.

## Таблиця станів і подій

| Стан \ Подія | checkIn | checkOut | cancel | after(closing time) | after(end of visit date) |
|---|---|---|---|---|---|
| **Issued** | → CheckedIn, якщо виконано умову; інакше reject (F5) | reject | → Cancelled | ignore | → Expired |
| **CheckedIn** | reject | → CheckedOut | reject | → CheckedIn / нагадування (F1) | ignore (F4) |
| **CheckedOut** | reject (F3) | reject | reject | n/a | n/a |
| **Cancelled** | reject (F2) | reject | reject | n/a | n/a |
| **Expired** | reject | reject | reject | n/a | n/a |

**→ Стан** — перехід; **reject** — дія зараз недозволена, користувач бачить повідомлення, нічого не змінюється; **ignore** — подія настала, але нічого не змінюється; **n/a** — подія не може настати: час відстежується лише для перепусток у стані Issued або CheckedIn.

## Знахідки

| # | Клітинка | Що показала таблиця | Рішення |
|---|---|---|---|
| F1 | CheckedIn × after(closing time) | Правило BR-6 є, але в життєвому циклі з ЛР №1 для нього немає стрілки: незрозуміло, що стається з перепусткою о 23:00. | Стан не змінюється, бо гість ще всередині. Додано перехід CheckedIn → CheckedIn з ефектом: виділити перепустку на екрані охоронця і надіслати мешканцю SMS. Окремий стан «гість затримався» не потрібен: дозволені дії ті самі, що й у CheckedIn. |
| F2 | Cancelled × checkIn | Мешканець скасовує перепустку саме тоді, коли гість стоїть на вході, а на екрані охоронця вона ще Issued. | Reject. Стан перевіряється в момент зміни, в одній транзакції з нею, а не за тим, що бачив охоронець. |
| F3 | CheckedOut × checkIn | Гість вийшов на годину і хоче повернутися за тим самим кодом. Вимоги про це мовчали. | Reject: перепустка на один вхід. Додано BR-8. Мешканець може замовити нову, бо CheckedOut не враховується в ліміті BR-1. |
| F4 | CheckedIn × after(end of visit date) | BR-4 говорить про кінець дня візиту. Якщо застосувати його до гостя, який ще всередині, перепустка стане Expired, і охоронець перестане бачити гостя серед присутніх. | Ignore. Expired можливий лише з Issued. Перепустка лишається CheckedIn, доки охоронець не випише гостя. |
| F5 | Issued × checkIn після 22:00 | З 22:00 до кінця дня перепустка ще Issued, але впустити гостя вже не можна (BR-3). До того ж о 22:30 можна було замовити перепустку на сьогодні, якою ніхто не зможе скористатися. | Reject: на вході перевіряється і стан, і час; невикористана перепустка стане Expired наприкінці дня. BR-2 і крок 2 UC1 уточнено: на сьогодні перепустку можна замовити лише до 22:00. |

## Тести, які випливають із моделі

| Тест | Події | Очікуваний результат | Що перевіряє |
|---|---|---|---|
| TC1 | request, checkIn, checkOut | CheckedOut | основний шлях |
| TC2 | request, checkIn з іншим номером документа | відмова; перепустка лишається Issued | умова checkIn |
| TC3 | request, cancel, checkIn | відмова; перепустка лишається Cancelled | F2 |
| TC4 | request, checkIn, checkOut, checkIn | відмова; перепустка лишається CheckedOut | F3 |
| TC5 | request, минув день візиту | Expired | подія за часом |
| TC6 | request, checkIn, минув день візиту | перепустка лишається CheckedIn | F4 |
| TC7 | request, checkIn о 22:30 у день візиту | відмова; перепустка лишається Issued | F5 |
