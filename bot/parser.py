"""Разбор сообщений вида «кофе 150», «150 такси», «обед 320 еда», «вчера кино 500»."""
import re
from dataclasses import dataclass

from .config import CATEGORIES


def _norm(s: str) -> str:
    return s.lower().replace("ё", "е")


# слова-названия категорий (в т.ч. формы единственного числа)
CATEGORY_NAMES = {_norm(c): c for c in CATEGORIES}
CATEGORY_NAMES.update({"развлечение": "развлечения", "подписка": "подписки"})

# начала слов, по которым определяется категория
KEYWORDS = {
    "еда": ["кофе", "чай", "обед", "завтрак", "ужин", "столов", "кафе", "ресторан", "пицц",
            "бургер", "шаурм", "продукт", "магазин", "перекус", "еда", "доставк", "булк",
            "хлеб", "молок", "пятероч", "магнит", "вкусвилл", "макдак", "kfc", "сладк", "вода"],
    "транспорт": ["такси", "метро", "автобус", "маршрутк", "проезд", "транспорт", "бензин",
                  "электричк", "билет на", "самолет", "поезд"],
    "жильё": ["общежити", "аренд", "квартир", "коммунал", "жиле", "жилье", "интернет дом"],
    "развлечения": ["кино", "театр", "концерт", "клуб", "игр", "боулинг", "бар", "караоке",
                    "вечерин", "квест", "стим", "steam"],
    "учёба": ["учебник", "печат", "распечат", "канцеляр", "курс", "тетрад", "ручк", "книг",
              "ксерокс", "экзамен"],
    "здоровье": ["аптек", "лекарств", "врач", "стомат", "витамин", "анализ", "таблетк"],
    "одежда": ["одежд", "футболк", "куртк", "кроссовк", "обув", "джинс", "свитер", "кофт"],
    "подписки": ["подписк", "spotify", "netflix", "youtube", "кинопоиск", "иви", "яндекс"],
}

CURRENCY_WORDS = {"р", "руб", "рублей", "рубля", "рубль", "rub", "rur"}

AMOUNT_RE = re.compile(
    r"(?P<num>\d{1,3}(?:[ \u00a0]\d{3})+(?:[.,]\d+)?|\d+(?:[.,]\d+)?)"
    r"(?P<k>\s*(?:тыс\.?|к|k)(?![а-яёa-z]))?",
    re.IGNORECASE,
)
WORD_RE = re.compile(r"[^\W\d_]+(?:-[^\W\d_]+)*")


@dataclass
class Parsed:
    amount: float
    category: str
    comment: str
    known: bool      # категория определена (явно или по ключевому слову)
    days_ago: int = 0


def normalize_category(word: str):
    """Название категории из слова или None."""
    return CATEGORY_NAMES.get(_norm(word))


def detect_category(word: str):
    w = _norm(word)
    for cat, stems in KEYWORDS.items():
        if any(w.startswith(_norm(st)) for st in stems):
            return cat
    return None


def parse_expense(text: str):
    """Возвращает Parsed или None, если в тексте нет суммы."""
    m = AMOUNT_RE.search(text)
    if not m:
        return None
    amount = float(m.group("num").replace(" ", "").replace("\u00a0", "").replace(",", "."))
    if m.group("k"):
        amount *= 1000
    if amount <= 0 or amount > 10_000_000:
        return None

    rest = text[:m.start()] + " " + text[m.end():]
    words = [w for w in WORD_RE.findall(rest) if _norm(w) not in CURRENCY_WORDS]

    days_ago = 0
    kept = []
    for w in words:
        if _norm(w) == "вчера":
            days_ago = 1
        elif _norm(w) == "позавчера":
            days_ago = 2
        else:
            kept.append(w)

    category, known, comment_words = "прочее", False, []
    for w in kept:  # явно указанная категория
        c = normalize_category(w)
        if c and not known:
            category, known = c, True
        else:
            comment_words.append(w)
    if not known:  # ищем по ключевым словам
        for w in comment_words:
            c = detect_category(w)
            if c:
                category, known = c, True
                break

    comment = " ".join(comment_words).strip() or category
    return Parsed(amount=amount, category=category, comment=comment[:100],
                  known=known, days_ago=days_ago)
