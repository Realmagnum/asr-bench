# Повторить проверку уверенности слов

[Отчёт](../experiments/word-confidence.md)

## Что нужно

1. Сборка эксперимента против upstream `alesha-pro/tinyasr-server` (commit `520e3754aa797eaa0768995863c92f3462ea60c`): ветка `exp/word-logp` в локальном форке (`.local/server-fork`), патч `tinyasr-server-logp.patch` в `tinyasr-eval/` вне публичного репозитория.

   Патч (7 файлов, +62/−12): `crates/tinyasr/src/lib.rs` (публичный `Lp` с `mean`, `min`, `last`, `alpha`, `n`), `text.rs` (`W.lps` — лог-вероятность каждого токена слова со флагом «буква/цифра» и метод `lp()`), `file.rs`/`session.rs` (слова несут `lp`), `tinypar.rs`/`ffi.rs` (слова TinyPar и FFI — `lp: Default::default()`, у перефразированных слов нет лог-вероятности движка), `src/http.rs` (`words_json` отдаёт `lp_mean`, `lp_min`, `lp_last`, `lp_alpha`, `lp_n`).

   ```bash
   cd .local/server-fork
   git checkout 520e3754aa797eaa0768995863c92f3462ea60c
   git apply /path/to/tinyasr-server-logp.patch
   git checkout -b exp/word-logp
   cargo build --release --locked
   ```
2. Модели на 16 кГц mono WAV: `tinyasr-eval/en-ru-uk.tzf.gz` (v1), `.local/ru-it-v2/model.tzf`, `.local/vad.onnx`; `.local/ref.jsonl` (FLEURS dev: id, text) и `.local/0000.wav`…`.local/0355.wav` ([подготовка](reproduce.md)); приватные 26 исправлений и 54 термина (`tinyasr-eval/review/`: `data/audio.json`, `annotations/review.json`, `recordings/recordings.jsonl`).
3. `uv run --python 3.12 --with rapidfuzz==4.0.1 python scripts/logp_eval.py` (либо venv с `rapidfuzz>=4.0.1`) и стандартная библиотека.

Пример (порты произвольные, по очереди, на питании от сети):

```bash
.local/server-fork/target/release/tinyasr-server --port 8791 --model .local/ru-it-v2/model.tzf --vad .local/vad.onnx --log .local/logp-v2.log &
.local/server-fork/target/release/tinyasr-server --port 8792 --model .local/ru-it/model.tzf   --vad .local/vad.onnx --log .local/logp-v1.log &
uv run --python 3.12 --with rapidfuzz==4.0.1 python scripts/logp_eval.py \
  --base-url http://127.0.0.1:8791 --name v2 --fleurs .local --review ../tinyasr-eval/review \
  --prompt-file .local/hints-all.txt --out results/word-confidence.json --dump .local/logp-words-v2.jsonl
uv run --python 3.12 --with rapidfuzz==4.0.1 python scripts/logp_eval.py \
  --base-url http://127.0.0.1:8792 --name v1 --fleurs .local --review ../tinyasr-eval/review \
  --prompt-file .local/hints-all.txt --out results/word-confidence.json --dump .local/logp-words-v1.jsonl
```

Файлы клипов уходят по два запроса (без подсказок и с ними); пословный дамп пишется в `.local/` (вне индекса, приватный текст в публикуемом репозитории не появляется). Итог сливается в один числовой файл: `results/word-confidence.json` (только числа по `scripts/privacy.py`). Для прикидки: `--limit 6` повторяет только первые 6 клипов каждого набора.

Остановить серверы: `pkill -f 'tinyasr-server.*8791'` и `pkill -f 'tinyasr-server.*8792'`.

## Что измеряется

`auroc`, `ci95` (bootstrap по клипам, 300 повторов, seed 1), `atFlagRate` (5/10/20% самых подозрительных слов в каждом клипе) и `atThreshold` (пороги по log-вероятности), `perClip` (тоже самое по клипу, как сделал бы клиент), `median`, `termWords` (канонические термины среди распознанных слов), `hintAdded`/`hintKept` (вхождения терминов, добавленные подсказками, и те, что есть в эталоне) — агрегаты только чисел.
