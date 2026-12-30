# Как повторить сравнение TinyASR и RU-IT

[Отчёт](../experiments/ru-it.md) · [Протокол](protocol.md) · [Базовая установка](reproduce.md)

## Публичный тест

Из корня репозитория подготовьте FLEURS dev и исходный TinyASR по [инструкции](reproduce.md). Нужны Python 3.12 с зависимостями проекта и FFmpeg. Штатные веса остаются в `.local/`. Для RU-IT используем тот же исполняемый файл и VAD через ссылки.

```bash
set -e
mkdir -m 700 .local/ru-it
ln -s ../tiny .local/ru-it/tiny
ln -s ../vad.onnx .local/ru-it/vad.onnx
curl -fL https://huggingface.co/alesha-pro/TinyASR-RU-IT/resolve/c3d8df9b27118436ae9df41742723c4b245c2f48/en-ru-uk.tzf.gz -o .local/ru-it/asr.gz
echo '19095dbbc304eb28293facf1270681c0ebb316311901f8fd925fce3454119645  .local/ru-it/asr.gz' | shasum -a 256 -c -
gzip -dc .local/ru-it/asr.gz > .local/ru-it/model.tzf
python scripts/fleurs.py tiny --runtime .local/ru-it --out ru-it.jsonl
python scripts/ru_it.py public > .local/ru-it-public.json
diff -u results/ru-it-public.json .local/ru-it-public.json
```

Сверка включает все 356 строк, [срезы и группировку](slices.md). Для исходных пяти моделей есть отдельная [проверка](../../scripts/verify.py). SHA-256 распакованных файлов:

- stock `model.tzf`: `78ab8bfdf294829dcc804ec9403283bb9ce4e69483ea59812c49ea5934b7ee69`
- RU-IT `model.tzf`: `93a098c8826cf91c36ecdcfb8b07a8687be23bdf7b69c4073edfa012b9924e36`
- `vad.onnx`: `f6f4407b41e05e277e7f5cfd9b9ae957b1dfe763c6076a934734c0b448e09b31`

## Свой архив

Локальный `.local/archive.jsonl`: `file` (путь, уникальное имя без расширения), `text` (выход исходной TinyASR), `sec` (число отсчётов после декодирования / 16000). Порядок нужен для отбора контроля и разрешения равных длительностей. Словарь — массив объектов с `canonical` и списком `patterns`. Не публикуйте входы, распознанный текст или логи. Перед заменой локальных выходов проверьте, что они относятся к той же выборке.

```bash
python scripts/ru_it.py infer --archive .local/archive.jsonl
python scripts/ru_it.py compare --archive .local/archive.jsonl --dictionary .local/dictionary.json
python scripts/tiny_speed.py .local/archive.jsonl
```

Вторая команда выводит парные агрегаты. `moreCanon` и `lessCanon` сравнивают число совпадений по всем строкам словаря, `sameWords` — равенство после нормализации FLEURS. `stockDedup` и `ruItDedup` считают по одному шаблону на уникальную строку `canonical`. Для прежних движков на том же наборе ключей используйте `ru_it.dedup(hyp, dictionary)`, где `hyp` — словарь распознанных текстов по ключу записи, `dictionary` — разобранный JSON. Сравнение написаний при устранении дублей точное, сам поиск нечувствителен к регистру.

Последнюю команду запускайте отдельно на macOS без других прогонов. Нужны ≥60 записей и хотя бы одна длительностью от 3 до 4 с включительно. Перед каждым набором замеров FFmpeg готовит единый временный файл PCM. Порядок процессов: stock → RU-IT → RU-IT → stock. RSS в байтах; длительности в секундах, p95 — элемент с рангом `ceil(0.95 × N)` при отсчёте с единицы.

## Проверка библиотеки из сервера

Собирается только статическая библиотека с C API. Для повторного прогона нужны пустые результаты RU-IT и минимум столько же непустых. Отбор как в [пилоте громкости](slices.md), громкость здесь не меняется.

```bash
git clone https://github.com/alesha-pro/tinyasr-server.git .local/server
git -C .local/server checkout 296e2a3cd035050cce0454dba810f66400fcfca7
(cd .local/server && cargo build --release --locked -p tinyasr --features c-api)
mkdir -m 700 .local/patched
ln -s ../ru-it/model.tzf .local/patched/model.tzf
ln -s ../vad.onnx .local/patched/vad.onnx
cc -O3 -I.local/server/crates/tinyasr/include scripts/tiny.c .local/server/target/release/libtinyasr.a -o .local/patched/tiny
python scripts/fleurs.py tiny --runtime .local/patched --out patched.jsonl
cmp .local/ru-it.jsonl .local/patched.jsonl
python scripts/ru_it.py rescue --archive .local/archive.jsonl
python scripts/ru_it.py noise
```

`noise` работает без архива. Создаёт 12 временных WAV: длина 1, 2 и 4 секунды, при каждой длине тишина и равномерный независимый шум с границами ±32, ±328, ±3277 в PCM16 (seed 42). Считаются непустые ответы каждого движка.
