# Curl Examples — Hanzo Decision API

Эти примеры показывают, как взаимодействовать с Kai serve через curl,
включая получение цен (row 16) и отправку решений (rows 1-15).

## Row 16 — Цены за миллион токенов

```bash
curl -s https://api.hanzo.ai/v1/models | python3 -m json.tool
```

Ответ включает список моделей с ценами в USD за 1M input/output токенов.

## Отправка решения (POST /v1/decisions)

```bash
curl -s -X POST http://127.0.0.1:8080/v1/decisions \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $HANZO_API_KEY" \
  -d '{
    "model": "kai",
    "state": "production-2026-12",
    "questions": ["What is the capital of France?"],
    "options": [["Paris", "London", "Berlin", "Madrid"]]
  }' | python3 -m json.tool
```

## Yes/No консистентность (3 одинаковых запроса)

```bash
# Вопрос 1
curl -s -X POST http://127.0.0.1:8080/v1/decisions \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $HANZO_API_KEY" \
  -d '{
    "model": "kai",
    "state": "yes_no_q1",
    "questions": ["Is 2+2 equal to 4?"],
    "options": [["yes", "no"]]
  }'

# Повторить 2 и 3 раза с тем же state, сравнить ответы
# Если все три одинаковы — yes (consistent), иначе — no
```

## Запуск yes_no_harness.py

```bash
python3 decision/yes_no_harness.py \
  --url http://127.0.0.1:8080 \
  --key "$HANZO_API_KEY" \
  --question "What is the capital of France?" \
  --options '["Paris","London","Berlin","Madrid"]'

python3 decision/yes_no_harness.py \
  --url http://127.0.0.1:8080 \
  --questions-file questions.jsonl \
  --options-file options.jsonl
```

## Outside replay (воспроизведение снаружи)

```bash
python3 decision/outside_replay.py \
  --results-dir decision/results \
  --tolerance 0.005
```

## Формат ответа /v1/decisions

```json
{
  "probabilities": [0.1, 0.7, 0.1, 0.1],
  "model": "kai",
  "state": "production-2026-12"
}
```
