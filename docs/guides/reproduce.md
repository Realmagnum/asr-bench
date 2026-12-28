# Повторить распознавание на FLEURS

[Руководства](README.md) · [Протокол](protocol.md) · [Контрольные метрики](../../RESULTS.md)

Проверяемый путь: macOS arm64, Python ≥3.11, FFmpeg, Git, curl, CMake, Xcode CLI Tools и Rust с поддержкой edition 2024. [Установите Python-зависимости](README.md). Все команды из корня проекта. Скачиваются только публичные данные и код. Изучите лицензии [FLEURS](https://huggingface.co/datasets/google/fleurs), движков и моделей до использования. Аудио, веса и бинарники хранятся локально.

## 1. Эталон

```bash
mkdir -p .local
base=https://huggingface.co/datasets/google/fleurs/resolve/main/data/ru_ru
curl -fL "$base/dev.tsv" -o .local/dev.tsv
curl -fL "$base/audio/dev.tar.gz" -o .local/dev.tar.gz
python scripts/fleurs.py prepare
```

`prepare` проверяет SHA-256 обоих файлов, сортирует строки TSV по имени WAV, берёт исходный текст из третьего столбца и готовит `.local/0000.wav` … `0355.wav`, моно PCM16 16 кГц. Не используйте порядок строк TSV как номер примера. Для другого среза создайте отдельный протокол.

## 2. GigaAM через transcribe.cpp

```bash
git clone https://github.com/handy-computer/transcribe.cpp.git .local/transcribe
git -C .local/transcribe checkout fcdf11ce393741db1bf7a84c9d3b6d74c6684866
git -C .local/transcribe submodule update --init --recursive
cmake -S .local/transcribe -B .local/build -DCMAKE_BUILD_TYPE=Release
cmake --build .local/build --target transcribe-cli -j 4
```

Скачайте нужные Q8_0 GGUF из [v3](https://huggingface.co/handy-computer/gigaam-v3-e2e-rnnt-gguf), [v4](https://huggingface.co/handy-computer/gigaam-v4-e2e-rnnt-gguf) или [Dev / Dev-10K](https://huggingface.co/alesha-pro/GigaAM-Dev-GGUF). Сохраните под короткими именами из списка ниже и сравните SHA-256. В тесте использовался готовый бинарник 0.6.0; новая сборка может отличаться из-за SDK, Metal и компилятора.

```bash
shasum -a 256 .local/*.gguf
python scripts/fleurs.py giga --cli .local/build/bin/transcribe-cli --model .local/v4.gguf --out v4.jsonl
```

Для остальных моделей замените `v4` в обоих именах. Размер пакета 4, таймкоды отключены. Если будет ошибка, проверьте наличие Metal и путь к модели. Повторный запуск требует нового имени результата.

## 3. Telegram TinyASR

```bash
git clone --filter=blob:none --no-checkout https://github.com/dkaraush/tinyasr.git .local/engine
git -C .local/engine checkout 39021c5372df3d311c9968583c60331e03ab097b -- Cargo.toml src include LICENSE README.md
cargo build --manifest-path .local/engine/Cargo.toml --release --features c-api
cc -O3 -I.local/engine/include scripts/tiny.c .local/engine/target/release/libtinyasr.a -o .local/tiny
base=https://huggingface.co/TelegramMessenger/TinyASR/resolve/main/models
curl -fL "$base/en-ru-uk.tzf.gz" -o .local/asr.gz
curl -fL "$base/silero_vad.onnx.gz" -o .local/vad.gz
gzip -dc .local/asr.gz > .local/model.tzf
gzip -dc .local/vad.gz > .local/vad.onnx
shasum -a 256 .local/asr.gz .local/vad.onnx
python scripts/fleurs.py tiny --out tiny.jsonl
python scripts/bench.py .local/tiny.jsonl --ref .local/ref.jsonl --baseline .local/v4.jsonl
```

Профиль: INT4 en-ru-uk, один выбранный язык `ru`, beam 4, 4 потока CPU, Silero VAD, файловый режим полного контекста. Время `pipeline_seconds` включает подготовку входа, в том числе запуск FFmpeg для TinyASR. Для сравнения скорости используйте [отдельный протокол](protocol.md#speed).

## Контрольные суммы исходного теста

```text
78d63b47723b7f8d78c6113a6ef983b5a86e2a86f6c273e1f5cb6967b1c4467a  v3.gguf
debd6179b9948beba5c60c0944285e577f732610dd50dee1233884e4b46e3e29  v4.gguf
058bf20a7e3ad2184b25178aa4ec00fcaf6f7622d4563641521d0e98f6b7448b  dev.gguf
357dd506d0b4420600d8167e0beccdfceadc522a018622a406a3a03d9d22cc85  dev10k.gguf
5215d4e6c90b9c119f1267862d83833ba5b6ea9c28c5df4ebefe4265e26f2f53  asr.gz
f6f4407b41e05e277e7f5cfd9b9ae957b1dfe763c6076a934734c0b448e09b31  vad.onnx
3073572e6391203b10a3581afb7734a2f67437bf7957a5916adbdfc5c8845980  transcribe-cli
```

Если веса изменились, зафиксируйте отдельную версию теста. Проверяйте число примеров и ошибок, затем WER и CER. GPU, версии FFmpeg и выравнивание при равной цене правок могут менять отдельные результаты. Сохраняйте расхождения и условия запуска.

## 4. Сверка по каждой фразе

Если все пять выходов названы `v3.jsonl`, `v4.jsonl`, `dev.jsonl`, `dev10k.jsonl` и `tiny.jsonl` в `.local/`, выполните `python scripts/verify.py`. При повторном прогоне на M1 28.12.2026 совпали все десять счётчиков в каждой из 1 780 строк. Проверялся запуск с локальным transcribe-cli и собранным адаптером TinyASR. Совпадение счётчиков не гарантирует идентичности текстов. GitHub Actions проверяет пересчёт из открытых чисел без загрузки моделей.
