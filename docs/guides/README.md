# Провести проверку

[Карта](../README.md) · [Инструменты](../../scripts/README.md)

Из корня репозитория, Python 3.11+:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r scripts/requirements.txt
```

| Задача | Следующий шаг |
|---|---|
| Пересчитать опубликованные таблицы без моделей | `python scripts/report.py`, затем `git diff --exit-code -- RESULTS.md` |
| Распознать FLEURS с нуля | [Данные, сборка, веса, сверка](reproduce.md) |
| Сравнить TinyASR и RU-IT | [Две модели, альтернативный декодер и замер скорости](ru-it.md) |
| Повторить расчёты по статье на Хабре | [Кластерные интервалы, цифры и громкость](slices.md) |
| Сравнить свои гипотезы с эталоном | [Формат JSONL и метрики](protocol.md) |
| Замерить скорость и память | [Отдельный замер](protocol.md#speed) |
| Добавить новую серию | [Шаблон](template.md) → [проверка перед публикацией](../../CONTRIBUTING.md) |

Для полного набора автоматических проверок: `python -m unittest discover -s scripts -v`. Все команды запускаются из корня. Выходы распознавания храните в `.local/`.
