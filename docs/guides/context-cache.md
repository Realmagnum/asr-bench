# Повторить проверку кэша графа подсказок

[Отчёт](../experiments/context-cache.md) · [Сервер v1.2](ru-it-v2.md) · [Запуск TinyASR](ru-it.md)

## Что нужно

1. Два HTTP-сервера на одном и том же `.tzf.gz`, с одинаковыми `--lang`, `--beam`, `--hotword-score`, `--max-hotwords`, `--itn`, `--threads` и VAD:
   - исходный `tinyasr-server` (commit `2e45ef69587fa4644ea64aba48ce5c7b118be7d7`);
   - сборка с `ContextCache`. Локальный патч и бинарник лежат в `tinyasr-eval/` вне публичного репозитория: `tinyasr-server-v1.2-context-cache.patch` и `tinyasr-server-v1.2-context-cache`.
2. Подготовленные WAV FLEURS dev в `.local/0000.wav`…`.local/0355.wav` (см. [подготовку](reproduce.md)).
3. Только стандартная библиотека Python 3; скрипт [scripts/cache_eval.py](../../scripts/cache_eval.py).

Патч включает:

- общий неизменяемый `ContextGraph` (`Arc`, в no_std — `Rc`) и методы `set_context_graph` у `Transcription` и `Session`;
- `ContextCache` в сервере: LRU на 8 записей, ключ по языку, `hotword_score` и нормализованному списку после `parse_hotwords`, повторное использование в HTTP и стриминговых маршрутах;
- сборка графа только при холодном промахе; горячие запросы граф не пересобирают.

Пример сборки с патчем:

```bash
cd .local/server
git apply /path/to/tinyasr-server-v1.2-context-cache.patch
cargo build --release --locked
cp target/release/tinyasr-server ../tinyasr-server-cache
```

## Запуск A/B

Запускайте на питании от сети, без фоновых распознаваний и по очереди, сохраняя одинаковые условия. Порты ниже выбраны произвольно.

```bash
.local/tinyasr-server-v12-original --model .local/ru-it-v2/asr.gz --vad .local/vad.onnx \
  --threads 4 --lang ru --beam 4 --max-hotwords 10000 --itn off --port 8770 --log .local/cache-base.log &
.local/tinyasr-server-cache --model .local/ru-it-v2/asr.gz --vad .local/vad.onnx \
  --threads 4 --lang ru --beam 4 --max-hotwords 10000 --itn off --port 8771 --log .local/cache-opt.log &
uv run --python 3.12 python scripts/cache_eval.py \
  --baseline http://127.0.0.1:8770 --cached http://127.0.0.1:8771 \
  --wav .local/0070.wav --repeats 10 --fleurs-dir .local \
  --prompt-file .local/hints-all.txt --prompt-label local > results/context-cache.json
```

`cache_eval.py` сам создаёт синтетические списки на 222, 2 000 и 10 000 терминов, делает 10 повторов, сравнивает тексты baseline и кэшированной сборки, проверяет все 356 файлов FLEURS с выбранным prompt-файлом и чередует prompt A(222)/пусто/B(2000)/A в файловом и потоковом API (6 и 4 проверки). Результат содержит только числовые поля: время, число терминов, `different=0` и счётчики изоляции; сами тексты и приватный словарь в JSON не пишутся. Для проверки без словаря пропустите `--prompt-file`; для проверки без FLEURS — `--fleurs-dir`.

Остановите серверы после теста: `pkill -f 'tinyasr-server.*8770'` и аналогично для 8771.
