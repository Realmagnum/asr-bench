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
- RU-IT на закрытом архиве: [словарь и переходы](ru-it-dictation.json), [повтор пустых ответов](ru-it-rescue.json), [скорость от сети](ru-it-speed.json). Среднее двух проходов. Первый замер [на батарее](ru-it-speed-battery.json) сохранён отдельно и в сравнение не входит. Сырые данные остаются локально. [Как повторить](../docs/guides/ru-it.md).
- [Сверка прежних моделей](ru-it-baselines.json): `canon` по всем строкам словаря, `dedup` после исключения повторного написания.
- [Тишина и синтетический шум](ru-it-noise.json): число ответов со словами на 12 сигналах без речи для двух движков с весами RU-IT.
- [Пустые ответы RU-IT](ru-it-empty.json), [пик-пилот](ru-it-peak.json): 13 пустых записей прослушаны владельцем и подтверждены как записи без речи; `onVerifiedEmpty` — сколько ложных непустых ответов дали модели и повторы на этих записях, `recovered` и `falseText` — итоги вмешательств, отдельно — изменения контроля и ложный текст на 12 шумах. [Разбор](../docs/experiments/ru-it.md#empty).
- [Подсказки терминов](ru-it-hints.json): три списка до/после, парные изменения, FLEURS и скорость. Сами списки и тексты остаются локально. [Как повторить](../docs/guides/ru-it.md).
- [v2 на FLEURS](ru-it-v2-public.json), [сводка v2](ru-it-v2.json), [архив v2](ru-it-v2-dictation.json), [скорость v2 и сервера v1.2](ru-it-v2-speed.json): сравнение с v1 и stock, подсказки, FLEURS через движок сервера, локальные проверки и тайминги. [Отчёт](../docs/experiments/ru-it-v2.md).
- [Кэш графа подсказок](context-cache.json): время baseline/cached на списках 0/222/2000/10000, холодный и горячий кэш, проверка совпадения всех 356 ответов FLEURS. [Отчёт](../docs/experiments/context-cache.md).

Складывать результаты разных снимков словаря нельзя. В таблицах моделей `stock_v4` — GGUF, а `v4_MPS` — ноябрьский прогон PyTorch.
