"""Что нового в каждой версии — показывается окошком после обновления и попадает на сайт."""
# ruff: noqa: E501 — фразы для людей не переносим посреди предложения

from __future__ import annotations

CHANGES: dict[str, dict[str, list[str]]] = {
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
