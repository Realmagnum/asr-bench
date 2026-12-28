# Данные для сверки

[Таблицы](../RESULTS.md) · [Методика](../docs/guides/protocol.md) · [Журнал](../docs/history.md)

- [november.json](november.json) — v3/v4, 166 терминов, тесты сжатия, 100 файлов для сравнения сегментации и 30 для оценки судьёй.
- [intermediate.json](intermediate.json) — контрольный прогон на 20 файлах, попарные предпочтения, альтернативный подсчёт Dev на 96 терминах. [Как интерпретировать](../docs/experiments/dev.md).
- [dictation.json](dictation.json) — одинаковые ID в декабре, 223 термина. `nov` — повторный подсчёт на ноябрьском срезе с декабрьским словарём; `distance` — расстояние до декабрьской v4 GGUF, даже для `nov`.
- [fleurs-counts.json](fleurs-counts.json) — по десять чисел на каждую **публичную** фразу. [Порядок и проверка](../docs/guides/reproduce.md).
- [speed.json](speed.json) — восемь замеров на одном подмножестве. [Единицы](../docs/guides/protocol.md#speed).
- [fleurs-groups.json](fleurs-groups.json) и [fleurs-slices.json](fleurs-slices.json) — группы публичных фраз, признак цифр, WER и интервалы по текстам. [Пересчитать](../docs/guides/slices.md).
- [peak.json](peak.json) — агрегаты на 33 пустых и 33 контрольных ответах TinyASR, пик амплитуды относительно полной шкалы. [Интерпретация](../docs/experiments/habr-1125866.md).

Складывать результаты разных снимков словаря нельзя. В таблицах моделей `stock_v4` — GGUF, а `v4_MPS` — ноябрьский прогон PyTorch.
