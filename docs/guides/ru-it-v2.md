# Повторить проверку TinyASR-RU-IT v2 и сервера v1.2

[Отчёт](../experiments/ru-it-v2.md) · [v1 и пустые ответы](ru-it.md) · [Базовое руководство](ru-it.md) · [Протокол](protocol.md)

## Веса и модель

Подготовьте FLEURS dev и исходную установку по [базовому руководству](ru-it.md), затем скачайте закреплённую v2. Сжатый SHA-256 проверяется до распаковки; распакованный файл занимает те же 38 257 705 байт, что v1.

```bash
set -e
mkdir -p .local/ru-it-v2
ln -sfn ../tiny .local/ru-it-v2/tiny
ln -sfn ../vad.onnx .local/ru-it-v2/vad.onnx
curl -fL https://huggingface.co/alesha-pro/TinyASR-RU-IT/resolve/f485418f3326d2b9c07fa233f4f529b9678b3b40/en-ru-uk.tzf.gz -o .local/ru-it-v2/asr.gz
echo '958637b6342deec87e18c991a19368440772367447c94f438f2d05c27f0515cf  .local/ru-it-v2/asr.gz' | shasum -a 256 -c -
gzip -dc .local/ru-it-v2/asr.gz > .local/ru-it-v2/model.tzf
shasum -a 256 .local/ru-it-v2/model.tzf   # 4edfacbfdcdc84450510b517172ef2244b6e1562eb85afbcb9e7c2ba3f05c8a8
python scripts/fleurs.py tiny --runtime .local/ru-it-v2 --out ru-it-v2.jsonl
python scripts/ru_it.py public --hyp .local/ru-it-v2.jsonl > .local/ru-it-v2-public.json
python scripts/ru_it.py infer --archive .local/archive.jsonl --runtime .local/ru-it-v2 --out .local/private-ru-it-v2.jsonl
python scripts/ru_it.py compare --archive .local/archive.jsonl --dictionary .local/dictionary.json --hyp .local/private-ru-it-v2.jsonl > .local/ru-it-v2-dictation.json
cmp results/ru-it-v2-public.json .local/ru-it-v2-public.json
```

## Сервер v1.2 и подсказки

Соберите закреплённый сервер и отдельный C-адаптер с подсказками. Лимит подсказок в сервере настраивается `--max-hotwords` (по умолчанию 2 000, до 10 000); в C API список фраз по-прежнему передаётся через `tinyasr_file_set_phrases`.

```bash
git -C .local/server fetch --depth 1 origin e6d20a9211f5d2f5fc8ae3e844d19c11f3d1cce3
git -C .local/server checkout -q FETCH_HEAD
(cd .local/server && cargo build --release --locked -p tinyasr --features c-api && cargo build --release --locked)
mkdir -p .local/ru-it-v2-hints
ln -sfn ../ru-it-v2/model.tzf .local/ru-it-v2-hints/model.tzf
ln -sfn ../vad.onnx .local/ru-it-v2-hints/vad.onnx
cc -O3 -DTINYASR_HINTS -I.local/server/crates/tinyasr/include scripts/tiny.c .local/server/target/release/libtinyasr.a -o .local/ru-it-v2-hints/tiny
python scripts/fleurs.py tiny --runtime .local/ru-it-v2-hints --out ru-it-v2-server.jsonl
python scripts/fleurs.py tiny --runtime .local/ru-it-v2-hints --phrases .local/hints.txt --out ru-it-v2-hints.jsonl
python scripts/ru_it.py infer --archive .local/archive.jsonl --runtime .local/ru-it-v2-hints --phrases .local/hints.txt --out .local/private-ru-it-v2-hints.jsonl
python scripts/hints.py compare --before .local/private-ru-it-v2.jsonl --after .local/private-ru-it-v2-hints.jsonl --dictionary .local/dictionary.json --targets .local/hints.txt
```

Для замеров скорости сравнивайте **один и тот же PCM** и одинаковое питание: `ru-it-v2` (upstream) и `ru-it-v2-hints` без файла фраз (движок v1.2). На M1 от сети короткие записи ускоряются движком примерно на 20%, смешанный батч — в пределах шума; не смешивайте замеры от батареи. Вызов `tiny_speed.measure(runtime, open_pcm_file, count)` из `scripts/tiny_speed.py` умеет `args`, но CLI-обёртка сравнивает только stock/v1.

## ITN и стриминг

```bash
.local/server/target/release/tinyasr-server --model .local/ru-it-v2/asr.gz --vad .local/vad.onnx \
  --port 8768 --threads 4 --lang ru --beam 4 --max-hotwords 10000 --itn off --log .local/v12-server.log
curl -s http://127.0.0.1:8768/v1/audio/transcriptions -F file=@.local/0002.wav -F itn=off
curl -s http://127.0.0.1:8768/v1/audio/transcriptions -F file=@.local/0002.wav -F itn=ru
ffmpeg -nostdin -v error -i .local/0002.wav -f s16le -ar 16000 -ac 1 - | \
  curl -sN -X POST -H 'Transfer-Encoding: chunked' --data-binary @- \
    'http://127.0.0.1:8768/v1/audio/stream?lang=ru&format=pcm_s16le&sample_rate=16000&chunk_ms=320'
```

ITN переводит числа из слов в цифры, но не заменяет тест диктовки цифр и букв: для него нужны отдельные размеченные последовательности. Временные файлы и логи остаются в `.local`, а страницы проверки пустых и расхождений — в локальном `tinyasr-eval/review` вне Git.
