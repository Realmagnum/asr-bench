# Проекты и источники результатов

[Главная](../README.md) · [Карта документации](README.md) · [Журнал экспериментов](history.md)

## С чего начался ASR Bench

При разработке [**ГолосЯки (Realmagnum/GolosYaka)**](https://github.com/Realmagnum/GolosYaka) нужно было выбрать локальный движок для macOS. В диктовке особенно заметны ошибки, которые теряются в среднем WER: пропущенное продолжение после паузы, неверное написание названия инструмента, точка посреди перечисления. Эти наблюдения определили, что проверять в дополнение к точности на чтении.

**Источник диктовок.** Записи накопились при повседневном использовании ГолосЯки. Приложение сохраняло аудио и текст на разных этапах обработки. Это позволило повторно подавать один звук разным моделям и отдельно проверять влияние словаря. Финальная заметка могла пройти редактуру, поэтому мы не используем её как дословный эталон. В ASR Bench опубликованы только сводные показатели закрытого корпуса.

**Источник экспериментов.** Значительная часть ноябрьских измерений выполнена в рамках разработки ГолосЯки. Например, в [исследовательских скриптах приложения](https://github.com/Realmagnum/GolosYaka/tree/main/research) сравнивали выходы v4, меняли точность энкодера и проверяли способы нарезки. ASR Bench объединяет эти результаты с последующими прогонами отдельных движков.

| Серия | Откуда получены данные | Что можно проверить |
|---|---|---|
| [Ранние проверки v3](experiments/v3.md) и [аудит границ](experiments/boundaries.md) | Диагностика диктовок в ГолосЯке, повторное распознавание участков аудио | Условия экспериментов и сводки по 278 границам |
| [v3 → v4](experiments/v4.md), [INT8 и AAC](experiments/compression.md), [VAD](experiments/segmentation.md) | Исторический вывод v3 из приложения и ноябрьские исследования v4 на его архиве | [1 455 записей, тесты сжатия и сегментации](../results/november.json) |
| [Dev и Dev-10K](experiments/dev.md), [TinyASR](experiments/tinyasr.md) | Отдельные запуски движков на 1 804 общих диктовках ГолосЯки; 60 из них отобраны для замера скорости | [Словарные метрики](../results/dictation.json) и [время процессов](../results/speed.json). Задержка интерфейса приложения сюда не входит |
| [Русская речь с эталоном](experiments/fleurs.md) | Открытый набор [Google FLEURS](https://huggingface.co/datasets/google/fleurs), `ru_ru`, `dev`, 356 фраз | Полный повтор распознавания и [пофразовая сверка](guides/reproduce.md) |

## Модели и конкретные сборки

| Проект | Роль в экспериментах |
|---|---|
| [GigaAM](https://github.com/salute-developers/GigaAM) · [v3](https://huggingface.co/ai-sage/GigaAM-v3) · [v4](https://huggingface.co/ai-sage/GigaAM-v4) | Базовые модели. В ноябре у v4 сравнивали головы raw и e2e; в декабре использовали e2e RNN-T. |
| [GigaAM Multilingual v2](https://huggingface.co/ai-sage/GigaAM-Multilingual-v2) | Отдельное сравнение с v4 на 40 коротких записях. В основной рейтинг не входит. |
| handy-computer · [v3 GGUF](https://huggingface.co/handy-computer/gigaam-v3-e2e-rnnt-gguf) · [v4 GGUF](https://huggingface.co/handy-computer/gigaam-v4-e2e-rnnt-gguf) | Сборки Q8_0 для воспроизводимого теста на FLEURS. Сборка v4 также участвовала в декабрьской проверке диктовок и скорости. |
| alesha-pro · [GigaAM-Dev-GGUF](https://huggingface.co/alesha-pro/GigaAM-Dev-GGUF) | Веса GigaAM-Dev и GigaAM-Dev-10K Q8_0 для сравнения технической лексики и обычной русской речи. |
| Telegram Messenger · [TinyASR](https://huggingface.co/TelegramMessenger/TinyASR) | Пакет `en-ru-uk` INT4 и Silero VAD. Язык распознавания — русский. |
| alesha-pro · [TinyASR-RU-IT](https://huggingface.co/alesha-pro/TinyASR-RU-IT) и [tinyasr-server](https://github.com/alesha-pro/tinyasr-server) | [Серия v1](experiments/ru-it.md) и [проверка v2 / сервера v1.2](experiments/ru-it-v2.md): замена INT4 в исходной библиотеке, подсказки, пустые ответы, ITN, стриминг и замер скорости. |
| [OpenAI Whisper](https://github.com/openai/whisper) · [whisper.cpp](https://github.com/ggml-org/whisper.cpp) | Whisper Medium Q5_0 использовали для контрольного распознавания в одном случае пропуска после паузы. Корпусного сравнения с Whisper здесь нет. |
| wonderu · [asr-ru-en-benchmark](https://github.com/wonderu/asr-ru-en-benchmark/tree/8a016337eeb88c6ace7bb920225b742597cbba60) | Внешний открытый бенчмарк русской, английской и смешанной речи с шумом. [Обзор методики](experiments/mixed.md); данные и числа принадлежат автору, мы их не воспроизводили. |
| Telegram Messenger · [train](https://huggingface.co/TelegramMessenger/TinyASR/tree/main/train) | Открытые рецепты подготовки данных, дообучения FP32, QAT и экспорта `.tzf.gz` для будущей гипотезы адаптации под голос. Не запускались. |

## Движки и инструменты

- [PyTorch](https://github.com/pytorch/pytorch) с MPS и [ONNX Runtime](https://github.com/microsoft/onnxruntime) — ноябрьское исследование v4 и проверка локального варианта для приложения.
- [handy-computer/transcribe.cpp](https://github.com/handy-computer/transcribe.cpp) — CLI для запуска GigaAM в GGUF на Metal. [dkaraush/tinyasr](https://github.com/dkaraush/tinyasr) — библиотека TinyASR на Rust, к которой обращается [адаптер ASR Bench](../scripts/tiny.c).
- [FFmpeg](https://ffmpeg.org/) — декодирование и приведение аудио к единому формату. [RapidFuzz](https://github.com/rapidfuzz/RapidFuzz) — выравнивание слов и подсчёт правок в [скрипте оценки](../scripts/bench.py).

Точные ревизии движков, SHA-256 весов и команды — в [руководстве по воспроизведению](guides/reproduce.md). Выводы и рекомендации относятся к измерениям ASR Bench на указанных данных и оборудовании.
