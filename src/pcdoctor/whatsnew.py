"""Что нового в каждой версии — показывается окошком после обновления и попадает на сайт."""
# ruff: noqa: E501 — фразы для людей не переносим посреди предложения

from __future__ import annotations

CHANGES: dict[str, dict[str, list[str]]] = {
    "2.7.0": {
        "uk": [
            "Тепер видно, чому комп’ютер вимкнувся сам: зникло живлення, він завис і його вимкнули кнопкою, збій сну, синій екран або помилки заліза.",
            "Поради в «Що знайдено» підібрані саме під цю причину. Для системного блока при зникненні живлення є порада про блок живлення.",
        ],
        "ru": [
            "Теперь видно, почему компьютер выключился сам: пропало питание, он завис и его выключили кнопкой, сбой сна, синий экран или ошибки железа.",
            "Советы в «Что найдено» подобраны именно под эту причину. Для системного блока при пропаже питания есть совет про блок питания.",
        ],
        "en": [
            "You can now see why the computer shut down by itself: power was lost, it froze and was turned off with the button, a sleep failure, a blue screen or hardware errors.",
            "The steps in «What was found» match that cause. For a desktop, a power loss also brings a tip about the power supply.",
        ],
        "uz": [
            "Endi kompyuter nega o‘zi o‘chgani ko‘rinadi: tok o‘chdi, qotib qoldi va tugma bilan o‘chirildi, uyqu nosozligi, ko‘k ekran yoki qurilma xatolari.",
            "«Nima topildi»dagi maslahatlar aynan shu sababga moslangan. Stol kompyuterida tok o‘chganda quvvat bloki haqida maslahat ham bor.",
        ],
    },
    "2.6.0": {
        "uk": [
            "Усе вікно намальоване заново з рівними, гладкими краями: картки, кнопки, перемикачі, смужки й кружечки.",
            "Унизу вікна видно версію програми.",
            "Автозапуск тепер видно в Диспетчері завдань → «Автозавантаження»: там його можна ввімкнути або вимкнути.",
        ],
        "ru": [
            "Всё окно нарисовано заново с ровными, гладкими краями: карточки, кнопки, переключатели, полоски и кружочки.",
            "Внизу окна видна версия программы.",
            "Автозапуск теперь виден в Диспетчере задач → «Автозагрузка»: там его можно включить или выключить.",
        ],
        "en": [
            "The whole window is redrawn with smooth, even edges: cards, buttons, switches, bars and dots.",
            "The program version is shown at the bottom of the window.",
            "Autostart now shows in Task Manager → Startup apps, where it can be turned on or off.",
        ],
        "uz": [
            "Butun oyna tekis, silliq qirralar bilan qayta chizildi: kartalar, tugmalar, almashtirgichlar, chiziqlar va doirachalar.",
            "Oyna pastida dastur versiyasi ko‘rinadi.",
            "Avtoyuklanish endi Vazifalar dispetcheri → «Avtoyuklanish»da ko‘rinadi: u yerda uni yoqish yoki o‘chirish mumkin.",
        ],
    },
    "2.5.2": {
        "uk": [
            "Оновлення приходять швидше: програма перевіряє сайт кожні 15 хвилин і щоразу, коли ви відкриваєте вікно.",
        ],
        "ru": [
            "Обновления приходят быстрее: программа проверяет сайт каждые 15 минут и каждый раз, когда вы открываете окно.",
        ],
        "en": [
            "Updates arrive sooner: the program checks its website every 15 minutes and whenever you open the window.",
        ],
        "uz": [
            "Yangilanishlar tezroq keladi: dastur saytni har 15 daqiqada va har safar oynani ochganingizda tekshiradi.",
        ],
    },
    "2.5.1": {
        "uk": [
            "Перемикач мови став охайнішим: рівні заокруглення, значок глобуса і плавний список.",
        ],
        "ru": [
            "Переключатель языка стал аккуратнее: ровные скругления, значок глобуса и плавный список.",
        ],
        "en": [
            "The language switch looks neater: smooth rounded edges, a globe icon and a softly appearing list.",
        ],
        "uz": [
            "Til almashtirgich chiroyliroq bo‘ldi: tekis burchaklar, globus belgisi va yumshoq ochiladigan ro‘yxat.",
        ],
    },
    "2.5.0": {
        "uk": [
            "Нова версія тепер помітна одразу: справа внизу вікна з’являється картка «Оновити», а коли вікно сховане — сповіщення Windows, яке можна натиснути.",
            "Програма перевіряє оновлення кожні пів години.",
            "Мову тепер вибирають зі списку вгорі вікна.",
            "Додано узбецьку мову (O‘zbekcha).",
        ],
        "ru": [
            "Новая версия теперь заметна сразу: справа внизу окна появляется карточка «Обновить», а когда окно спрятано — уведомление Windows, на которое можно нажать.",
            "Программа проверяет обновления каждые полчаса.",
            "Язык теперь выбирают из списка вверху окна.",
            "Добавлен узбекский язык (O‘zbekcha).",
        ],
        "en": [
            "A new version is noticed right away: an «Update» card appears at the bottom right of the window, and a clickable Windows notification when the window is hidden.",
            "The program checks for updates every half hour.",
            "The language is now picked from a list at the top of the window.",
            "Uzbek (O‘zbekcha) has been added.",
        ],
        "uz": [
            "Yangi versiya darhol ko‘rinadi: oynaning pastki o‘ng burchagida «Yangilash» kartasi chiqadi, oyna yashirin bo‘lsa — bosish mumkin bo‘lgan Windows bildirishnomasi.",
            "Dastur yangilanishlarni har yarim soatda tekshiradi.",
            "Til endi oyna tepasidagi ro‘yxatdan tanlanadi.",
            "O‘zbek tili qo‘shildi.",
        ],
    },
    "2.4.1": {
        "uk": [
            "Збільшений графік тепер один на весь екран: інші плавно ховаються й так само повертаються.",
            "Програма запам’ятовує розмір і місце вікна та вкладку, де ви були.",
            "Швидкі клавіші: Ctrl+1…5 — вкладки, F5 — оновити, Esc — зменшити графік.",
            "Звіт для ШІ: помічник відповідає коротше й зрозуміліше, з оцінкою-світлофором і планом.",
            "Напис «пауза / у реальному часі» змінюється одразу.",
        ],
        "ru": [
            "Увеличенный график теперь один на весь экран: остальные плавно прячутся и так же возвращаются.",
            "Программа запоминает размер и место окна и вкладку, где вы были.",
            "Быстрые клавиши: Ctrl+1…5 — вкладки, F5 — обновить, Esc — уменьшить график.",
            "Отчёт для ИИ: помощник отвечает короче и понятнее, с оценкой-светофором и планом.",
            "Надпись «пауза / в реальном времени» меняется сразу.",
        ],
        "en": [
            "An enlarged chart now has the screen to itself: the others slide away and come back smoothly.",
            "The program remembers the window size, position and the tab you were on.",
            "Shortcuts: Ctrl+1…5 — tabs, F5 — refresh, Esc — shrink the chart.",
            "AI report: the assistant answers shorter and clearer, with a traffic-light verdict and a plan.",
            "The «paused / live» label switches right away.",
        ],
    },
    "2.4.0": {
        "uk": [
            "Програма оновлюється сама: нові версії завантажуються й ставляться без вашої участі.",
            "Графіки в «Історії» збільшуються натисканням, ще одне натискання — назад.",
            "Сторінки прокручуються плавніше.",
            "Коли вікно згорнуте, Windows нагадує, що pcdoctor працює у фоні.",
            "Після кожного оновлення — оце віконце з новинками.",
        ],
        "ru": [
            "Программа обновляется сама: новые версии скачиваются и ставятся без вашего участия.",
            "Графики в «Истории» увеличиваются нажатием, ещё одно нажатие — обратно.",
            "Страницы прокручиваются плавнее.",
            "Когда окно свёрнуто, Windows напоминает, что pcdoctor работает в фоне.",
            "После каждого обновления — вот это окошко с новинками.",
        ],
        "en": [
            "The program updates itself: new versions download and install on their own.",
            "Charts in «History» grow when clicked; click again to put them back.",
            "Smoother page scrolling.",
            "When the window is minimized, Windows reminds you pcdoctor runs in the background.",
            "After every update — this little window with what's new.",
        ],
    },
    "2.3.0": {
        "uk": ["Батарея, інтернет, «Порядок» (місце й автозавантаження), великий текст."],
        "ru": ["Батарея, интернет, «Порядок» (место и автозагрузка), крупный текст."],
        "en": ["Battery, internet, «Tidy up» (disk space and startup), larger text."],
    },
}


def items(version: str, lang: str) -> list[str]:
    entry = CHANGES.get(version) or {}
    return entry.get(lang) or entry.get("en") or []
