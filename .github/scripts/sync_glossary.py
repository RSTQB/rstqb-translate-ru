"""Сверить глоссарий с ISTQB, сохранив порядок строк и дополнения RSTQB."""

import html
import json
import re
from pathlib import Path
from urllib.request import Request, urlopen

API = "https://api.glossary.istqb.org/v1/search"
GLOSSARY = Path("skills/rstqb-translate-ru/references/glossary.md")
HEADER = "| English | Русский |\n| --- | --- |\n"


def fetch(page):
    query = {
        "term": "", "all_results": False, "page": page, "limit": 1500,
        "exact_matches_first": True, "second_language": "ru_RU",
    }
    request = Request(API, data=json.dumps(query).encode(), headers={
        "Accept-Language": "en_US", "Accept": "application/json",
        "Content-Type": "application/json",
    })
    with urlopen(request, timeout=60) as response:
        return json.load(response)


def name(term):
    value = html.unescape(term["name"]).strip()
    if not value or re.search(r"[\x00-\x1f|<>\[\]\\@*_~\x60]", value):
        raise ValueError(f"Недопустимое название в карточке {term['id']}")
    return value


def download():
    pairs, seen = {}, set()
    page = 1
    while True:
        response = fetch(page)
        meta, rows = response["meta"], response["data"]
        if page == 1:
            total, last = meta["total"], meta["last_page"]
        if (not rows or meta["current_page"] != page or meta["total"] != total
                or meta["last_page"] != last or meta["from"] != len(seen) + 1
                or meta["to"] != len(seen) + len(rows) or meta["to"] > total):
            raise ValueError(f"Неполная или несогласованная страница {page}")
        for row in rows:
            en, ru = row["accept_language"], row["secondary_language"]
            key = en["id"]
            if key in seen or en["old_version"] is not False:
                raise ValueError(f"Повторная или устаревшая карточка {key}")
            seen.add(key)
            if ru is None:
                continue
            if ru["id"] != key or ru["newest"] is not True:
                raise ValueError(f"Проверьте русский перевод карточки {key}")
            english = name(en)
            if english.casefold() in pairs:
                raise ValueError(f"Повтор термина {english}")
            pairs[english.casefold()] = (english, name(ru))
        if page == last:
            break
        page += 1
    if len(seen) != total or not pairs:
        raise ValueError("Выгрузка неполна или нет русских переводов")
    return pairs


def read_table(table):
    pairs = {}
    for line in table.strip().splitlines():
        match = re.fullmatch(r"\| ([^|]+) \| ([^|]+) \|", line)
        if not match or match[1].casefold() in pairs:
            raise ValueError(f"Проверьте строку глоссария {line!r}")
        pairs[match[1].casefold()] = match.groups()
    if not pairs:
        raise ValueError("Таблица глоссария пуста")
    return pairs


def sync():
    source = GLOSSARY.read_text(encoding="utf-8")
    heading, rows = source.split(HEADER)
    old = read_table(rows)
    official = download()

    # Замена значения сохраняет позицию термина. Новые строки идут в порядке API.
    merged = old | official
    table = "".join(f"| {en} | {ru} |\n" for en, ru in merged.values())
    if read_table(table) != merged:
        raise ValueError("Ошибка формирования таблицы")
    result = heading + HEADER + table
    if result == source:
        print(f"Изменений нет. Сверено пар ISTQB — {len(official)}.")
        return

    added = len(merged) - len(old)
    changed = sum(merged[key] != value for key, value in old.items())
    print(f"По данным [ISTQB](https://glossary.istqb.org/) добавлено {added}, "
          f"изменено {changed}. Всего пар в глоссарии — {len(merged)}.")
    GLOSSARY.write_text(result, encoding="utf-8")


if __name__ == "__main__":
    sync()
