# Данные для сверки

[Таблицы](../RESULTS.md) · [Методика](../docs/guides/protocol.md) · [Журнал](../docs/history.md)

- [november.json](november.json) — v3/v4, 166 терминов, тесты сжатия, 100 файлов для сравнения сегментации и 30 для оценки судьёй.
- [intermediate.json](intermediate.json) — контрольный прогон на 20 файлах, попарные предпочтения, альтернативный подсчёт Dev на 96 терминах. [Как интерпретировать](../docs/experiments/dev.md).
- [dictation.json](dictation.json) — одинаковые ID в декабре, 223 термина. `nov` — повторный подсчёт на ноябрьском срезе с декабрьским словарём; `distance` — расстояние до декабрьской v4 GGUF, даже для `nov`.
- [fleurs-counts.json](fleurs-counts.json) — по десять чисел на каждую **публичную** фразу. [Порядок и проверка](../docs/guides/reproduce.md).
- [speed.json](speed.json) — восемь замеров на одном подмножестве. [Единицы](../docs/guides/protocol.md#speed).
- [fleurs-groups.json](fleurs-groups.json) и [fleurs-slices.json](fleurs-slices.json) — группы публичных фраз, признак цифр, WER и интервалы по текстам. [Пересчитать](../docs/guides/slices.md).
- [peak.json](peak.json) — агрегаты на 33 пустых и 33 контрольных ответах TinyASR, пик амплитуды относительно полной шкалы. [Интерпретация](../docs/experiments/habr-1125866.md).
- [RU-IT на FLEURS](ru-it-public.json) — `rows` в порядке исходных счётчиков, сводка, срезы и парные сравнения с пятью моделями. [Отчёт](../docs/experiments/ru-it.md).
- RU-IT на закрытом архиве: [словарь и переходы](ru-it-dictation.json), [повтор пустых ответов](ru-it-rescue.json), [скорость](ru-it-speed.json). Скорость измерена на батарее с энергосбережением, среднее двух проходов. Сырые данные остаются локально. [Как повторить](../docs/guides/ru-it.md).
- [Сверка прежних моделей](ru-it-baselines.json): `canon` по всем строкам словаря, `dedup` после исключения повторного написания.
- [Тишина и синтетический шум](ru-it-noise.json): число ответов со словами на 12 сигналах без речи для двух движков с весами RU-IT.

Складывать результаты разных снимков словаря нельзя. В таблицах моделей `stock_v4` — GGUF, а `v4_MPS` — ноябрьский прогон PyTorch.
