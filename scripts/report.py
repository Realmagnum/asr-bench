"""Rebuild the public comparison from the published sufficient statistics."""

import json
from pathlib import Path
from statistics import mean

from bench import paired, summarize


def data(name):
    return json.loads(Path(f"results/{name}.json").read_text())


def render():
    rows = data("fleurs-counts")
    corpus = data("dictation")
    speed = data("speed")
    lines = [
        "# Результаты · 14–31 декабря 2026",
        "[Обзор](README.md) · [Протокол](docs/guides/protocol.md) · [История](docs/history.md) · [Разбор результатов](docs/experiments/README.md)",
        "\nАрхив диктовок и ранние эксперименты — [ГолосЯка](https://github.com/Realmagnum/GolosYaka). Эталонные фразы — [FLEURS](https://huggingface.co/datasets/google/fleurs). [Модели, движки и источники данных](docs/sources.md).\n",
        "[Серия 31 декабря: TinyASR-RU-IT](docs/experiments/ru-it.md) · Сравнение весов, повтор скорости и проверка движка сервера. Ниже сохранены исходные таблицы 14–28 декабря.\n",
        "## 1 · Чтение с эталоном — FLEURS ru_ru dev",
        "356 фраз · 6 501 слово · 39 276 символов без пробелов. WER, CER и F1 в процентах. Точные фразы сравниваются после нормализации.",
    ]

    def table(header, records):
        lines.extend(["", "| " + header + " |", "|" + "---|" * (header.count("|") + 1)])
        for record in records:
            lines.append(
                "| "
                + " | ".join(f"{v:.2f}" if type(v) == float else str(v) for v in record)
                + " |"
            )
        lines.append("")

    labels = {
        "stock_v3": "GigaAM v3",
        "stock_v4": "GigaAM v4",
        "dev": "Dev",
        "dev10k": "Dev-10K",
        "TinyASR": "TinyASR",
        "v3": "v3",
        "v4_MPS": "v4 MPS",
    }
    stats = {m: summarize(r) for m, r in rows.items()}
    table(
        "Модель | WER ↓ | CER ↓ | Замены | Удаления | Вставки | Точные ↑ | F1 знаков ↑",
        (
            [labels[m]]
            + [
                r[k]
                for k in (
                    "WER",
                    "CER",
                    "replace",
                    "delete",
                    "insert",
                    "exact",
                    "punctF1",
                )
            ]
            for m, r in stats.items()
        ),
    )
    lines.append(
        "Разница WER: TinyASR минус указанная модель, п.п. Положительное значение означает больше ошибок у TinyASR. Парный bootstrap по записям. Повторяющиеся тексты могут сузить интервал."
    )
    comparisons = []
    for m in rows:
        if m == "TinyASR":
            continue
        pair = paired(rows["TinyASR"], rows[m])
        comparisons.append(
            [
                labels[m],
                stats["TinyASR"]["WER"] - stats[m]["WER"],
                " … ".join(f"{x:.2f}" for x in pair["deltaCI"]),
                *pair["betterTieWorse"],
            ]
        )
    table("Соперник | Δ WER | 95% интервал | Tiny лучше | Равно | Хуже", comparisons)
    lines.extend(
        [
            "## 2 · Техническая диктовка — закрытый корпус",
            "1 804 записи · 10,43 ч · 223 термина. Канон — совпадение со словарным написанием. Шаблон — возможная транслитерация. Оба счётчика зависят от словаря и пропусков. Ручной разметки нет.",
        ]
    )
    for key, title in [
        ("all", "Все записи"),
        ("short", "До 26 с включительно"),
        ("long", "Более 30 с"),
        ("nov", "Ноябрьские 1 455 записей с декабрьским словарём"),
    ]:
        lines.append("### " + title)
        table(
            "Модель | N | Слов | Пусто | Каноны | На 1000 | Разных | С каноном | Шаблоны | На 1000 | С шаблоном",
            (
                [
                    labels[m],
                    r["n"],
                    r["words"],
                    r["empty"],
                    r["canon"],
                    1000 * r["canon"] / r["words"],
                    r["distinct"],
                    r["withCanon"],
                    r["patterns"],
                    1000 * r["patterns"] / r["words"],
                    r["withPattern"],
                ]
                for m, r in corpus[key].items()
            ),
        )
    lines.append("### Расхождение с v4 на всех 1 804 записях")
    table(
        "Модель | Совпало | Расстояние, % | Сильное сокращение | Латиница / 100 | Запятые / 100 | Концы фраз / 100",
        (
            [labels[m], r["equal"], r["distance"], r["half"]]
            + [100 * r[k] / r["words"] for k in ("latin", "comma", "ends")]
            for m, r in corpus["all"].items()
        ),
    )
    lines.extend(
        [
            "У TinyASR 33 результата без слов. В 29 случаях обе модели v4 и Dev выдали текст, в 21 он совпал после нормализации. Аудио вручную не проверялось. Из 37 493 меток слов TinyASR ни одна не вышла за границы с допуском +100 мс и не имела отрицательной длительности. Это проверка формата, точность выравнивания неизвестна.",
            "## 3 · Стоимость распознавания — Apple M1, 16 ГБ",
            "60 записей · 20,2 мин · два прохода в обратном порядке. Средние значения, для RSS — максимум. Секунды на час экстраполированы.",
        ]
    )

    def performance(m):
        runs = [r for r in speed["runs"] if r["model"] == m]

        def avg(k):
            return mean(r[k] for r in runs)

        rtf = avg("wall") / speed["sec"]
        return [
            m,
            avg("MB"),
            avg("load") * 1000,
            avg("wall"),
            f"{rtf:.5f}",
            1 / rtf,
            3600 * rtf,
            avg("p50") * 1000,
            avg("p95") * 1000,
            max(r["rss"] for r in runs) / 1e6,
            avg("cpu"),
        ]

    table(
        "Модель | МБ весов | Старт мс | Время с | RTF ↓ | × RT ↑ | с/ч | p50 мс | p95 мс | RSS МБ | CPU с",
        map(performance, ["v4", "Dev", "Dev-10K", "TinyASR"]),
    )
    lines.append(
        "TinyASR: архив ASR 33,4 МБ, распакованные веса с VAD 40,46 МБ. RSS измеряет весь процесс, без отдельного учёта GPU. Значения p50/p95 из разных внутренних таймеров. Кэш влияет на старт. [Как интерпретировать](docs/guides/protocol.md#speed)."
    )
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    Path("RESULTS.md").write_text(render(), encoding="utf8")
