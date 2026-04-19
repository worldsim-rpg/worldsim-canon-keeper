# worldsim-canon-keeper

Хранитель канона. Проверяет целостность сгенерированного/обновлённого
мира и возвращает список проблем + (опционально) патчи-починки.

Часть игры **worldsim** (текстовая RPG с LLM-генерируемым миром).

## Когда вызывается

1. **После `world_init`** — полная проверка свежесгенерированного мира
   (есть ли ссылки на несуществующие id, связный ли граф локаций,
   все ли NPC привязаны к существующим локациям и т.д.).
2. **Перед коммитом `TurnPatch`** — что патч не ломает инварианты
   (монотонность arc.progress, неоживление мёртвых, знания
   только прибавляются и т.п.).

## API

```python
from worldsim_canon_keeper import validate

result = validate(
    {"mode": "init", "snapshot": {...}},
    client=client,
    model="claude-haiku-4-5-20251001",
)
# result: {"ok": bool, "issues": [str, ...], "fixed": [PatchOp, ...]}
```

- `mode`: `"init"` | `"patch"`.
- В режиме `patch` передаёшь ещё `"patch": {...}` (TurnPatch) и
  `"snapshot_before": {...}`.

## Структура

- `prompts/consistency_check.md` — LLM-часть проверки (нарративная
  связность, правдоподобие).
- `src/worldsim_canon_keeper/agent.py` — детерминированная часть
  (ссылочная целостность, монотонность) + вызов LLM для soft-уровня.

## Разработка

```bash
pip install -e .
python -m pytest -q
```

См. [CLAUDE.md](CLAUDE.md) для правил Claude Code.
