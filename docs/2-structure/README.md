# ЛР №2 — Структура і дані

## Діаграма класів (модель предметної області)

```mermaid
classDiagram
    direction LR
    class Dormitory {
        name
        address
    }
    class Room {
        number
        floor
        capacity
    }
    class Resident {
        name
        phone
        /activePasses
    }
    class SecurityGuard {
        name
    }
    class Guest {
        name
        phone
        documentNumber
    }
    class GuestPass {
        visitDate
        passCode
        createdAt
        checkedInAt
        checkedOutAt
        status : GuestPassStatus
    }
    class GuestPassStatus {
        <<enumeration>>
        Issued
        CheckedIn
        CheckedOut
        Cancelled
        Expired
    }
    Dormitory "1" *-- "1..*" Room : has
    Resident "0..*" -- "0..1" Room : lives in
    SecurityGuard "0..*" -- "1" Dormitory : works at
    Resident "1" -- "0..*" GuestPass : requests
    GuestPass "0..*" -- "1" Guest : is for
    SecurityGuard "0..1" -- "0..*" GuestPass : checks in
    SecurityGuard "0..1" -- "0..*" GuestPass : checks out
    GuestPass ..> GuestPassStatus
```

**Як читати зв'язки (в обидва боки):**

- **Dormitory has Room.** Гуртожиток має одну або більше кімнат; кімната належить рівно одному гуртожитку. Це композиція: кімната не існує без свого гуртожитку і зникає разом із ним.
- **Resident lives in Room.** Мешканець живе щонайбільше в одній кімнаті: виселеного мешканця не видаляють, щоб зберегти історію перепусток, але кімнати в нього вже немає. У кімнаті живе нуль або більше мешканців (порожня кімната можлива); верхню межу задає її місткість `capacity`.
- **SecurityGuard works at Dormitory.** Охоронець працює в одному гуртожитку; у гуртожитку може бути будь-яка кількість охоронців.
- **Resident requests GuestPass.** Мешканець з часом замовляє будь-яку кількість перепусток; перепустку замовив рівно один мешканець.
- **GuestPass is for Guest.** Перепустка видана рівно одному гостю; гість може мати будь-яку кількість перепусток (приходить у різні дні або до різних мешканців).
- **SecurityGuard checks in GuestPass.** Охоронець впускає гостей за будь-якою кількістю перепусток; перепустку відмітив на вході не більше ніж один охоронець — жодного, поки гість не прийшов.
- **SecurityGuard checks out GuestPass.** Так само для виходу. Це окремий зв'язок, бо впускати і випускати може різний охоронець (змінилася зміна).

`/activePasses` — похідний атрибут: кількість перепусток мешканця в стані Issued або CheckedIn. Його обчислюють, а не зберігають.

`GuestPass` — окремий клас між `Resident` і `Guest`: у перепустки є власні факти (дата візиту, код, час входу й виходу, статус), тому це не просто лінія між мешканцем і гостем. Перепустка не є частиною мешканця чи гостя: вона має залишитися в історії, навіть якщо мешканець виселився, тому тут звичайна асоціація, а не композиція.

`documentNumber` — номер документа гостя. За ним охоронець на вході перевіряє, що прийшов саме той, на кого видано перепустку (BR-7).

Окремого атрибута «термін дії» немає: перепустка діє один день, і цей день — `visitDate` (BR-2, BR-4). Друга дата повторювала б той самий факт.

**Правила, які діаграма не може показати:** у мешканця не більше 2 активних перепусток одночасно (BR-1); у кімнаті не більше мешканців, ніж її місткість.

### Перевірка на конкретних ситуаціях

| Ситуація | Має бути | Що каже діаграма |
|---|---|---|
| Гість Олег приходить у понеділок до Ані, а в середу — до Петра | можливо | `GuestPass "0..*" -- "1" Guest`: в Олега дві перепустки ✓ |
| Перепустка без гостя | неможливо | `"1" Guest` — рівно один гість ✓ |
| Гостя впустив один охоронець, а випустив інший | можливо | два окремі зв'язки checks in / checks out ✓ |
| Мешканець виселився, а його перепустки лишилися в історії | можливо | `Resident "0..*" -- "0..1" Room`: мешканець без кімнати ✓ |
| У мешканця три активні перепустки | неможливо | діаграма це дозволяє — тому BR-1 записано окремо |

## ERD

```mermaid
erDiagram
    dormitories ||--|{ rooms : has
    residents }o--o| rooms : "lives in"
    security_guards }o--|| dormitories : "works at"
    residents ||--o{ guest_passes : requests
    guest_passes }o--|| guests : "is for"
    security_guards |o--o{ guest_passes : "checks in"
    security_guards |o--o{ guest_passes : "checks out"

    dormitories {
        integer id PK
        text name
        text address
    }
    rooms {
        integer id PK
        integer dormitory_id FK
        text number
        integer floor
        integer capacity
    }
    residents {
        integer id PK
        integer room_id FK
        text name
        text phone UK
    }
    security_guards {
        integer id PK
        integer dormitory_id FK
        text name
    }
    guests {
        integer id PK
        text name
        text phone
        text document_number UK
    }
    guest_passes {
        integer id PK
        integer resident_id FK
        integer guest_id FK
        integer checked_in_by FK
        integer checked_out_by FK
        date visit_date
        text pass_code
        timestamp created_at
        timestamp checked_in_at
        timestamp checked_out_at
        text status
    }
    sms_outbox {
        integer id PK
        text phone
        text message
        timestamp created_at
        timestamp sent_at
    }
```

`sms_outbox` — технічна таблиця: SMS, які чекають на надсилання (розширення 6a в UC1; причину буде описано в ADR у ЛР №4). У неї немає класу в моделі предметної області, тому вона є лише в ERD.

## Від діаграми класів до ERD

| У діаграмі класів | В ERD | Правило |
|---|---|---|
| клас `GuestPass` | таблиця `guest_passes` | клас стає таблицею; назва — у множині, snake_case |
| — (у класах немає ідентифікаторів) | `id PK` у кожній таблиці | таблиці потрібен ключ, щоб інші таблиці могли на неї посилатися |
| `GuestPass.visitDate` | `guest_passes.visit_date` | атрибут стає стовпцем із типом; camelCase у класах, snake_case у базі |
| `Resident.phone`, `Guest.documentNumber` | `residents.phone UK`, `guests.document_number UK` | значення, яке не може повторюватися, стає унікальним ключем |
| `Dormitory "1" *-- "1..*" Room` | `rooms.dormitory_id FK` + `ON DELETE CASCADE` | композиція: один-до-багатьох, зовнішній ключ на боці «багато»; частина видаляється разом із цілим |
| `Resident "0..*" -- "0..1" Room` | `residents.room_id FK`, може бути NULL | один-до-багатьох: зовнішній ключ на боці «багато»; кратність «0..1» — ключ може бути порожнім (мешканець виселився) |
| `SecurityGuard "0..*" -- "1" Dormitory` | `security_guards.dormitory_id FK` | один-до-багатьох |
| `Resident "1" -- "0..*" GuestPass` | `guest_passes.resident_id FK`, NOT NULL | один-до-багатьох; кратність «рівно 1» — NOT NULL |
| `GuestPass "0..*" -- "1" Guest` | `guest_passes.guest_id FK` | один-до-багатьох |
| `SecurityGuard "0..1" -- "0..*" GuestPass : checks in` | `guest_passes.checked_in_by FK`, може бути NULL | кратність «0..1» — зовнішній ключ, який може бути порожнім |
| `SecurityGuard "0..1" -- "0..*" GuestPass : checks out` | `guest_passes.checked_out_by FK`, може бути NULL | так само: порожній, доки гість не вийшов |
| `status : GuestPassStatus` | `guest_passes.status` | перелік стає текстовим стовпцем із фіксованим списком значень |
| `/activePasses` | — | похідний атрибут: обчислюється запитом, не зберігається |

### Правила, які не можуть забезпечити ключі

- **Не більше 2 активних перепусток у мешканця (BR-1).** Унікальний індекс уміє сказати «не більше однієї», але не «не більше двох». Тому правило перевіряє код: підрахунок активних перепусток і вставка нової виконуються в одній транзакції, щоб два одночасні запити не створили третю перепустку.
- **Мешканців у кімнаті не більше, ніж її місткість.** Перевіряє код, який заселяє мешканця. Заселення не входить до варіантів використання цієї системи.
- **Перепустка в стані CheckedIn або CheckedOut має час входу.** Обмеження `CHECK` на `guest_passes`: якщо `status` — CheckedIn або CheckedOut, то `checked_in_at` не порожній.
- **Дата візиту — не далі ніж за 7 днів (BR-2).** Перевіряє код під час замовлення перепустки (крок 2 UC1).

Що, навпаки, ключ забезпечити може: код перепустки не повторюється в межах однієї дати візиту — складений унікальний ключ `UNIQUE (visit_date, pass_code)`. На ERD його не видно, бо Mermaid позначає `UK` лише для окремих стовпців.
