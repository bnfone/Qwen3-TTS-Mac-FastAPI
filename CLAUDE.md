# Claude Code Instructions for Qwen3-TTS Mac FastAPI

## Documentation Rule
**Always update `README.md`** when:
- Adding new features or API endpoints
- Changing request/response schemas
- Modifying configuration variables
- Fixing significant bugs that change behavior

Keep these README sections in sync with code:
- "API Reference" — endpoint list, request fields, response shapes
- "Configuration" — `.env` variable table

## Testing Rule
After adding or changing backend logic, check if existing tests in `tests/` need updating.
Run tests with: `source .venv/bin/activate && pytest tests/ -v`

## Architecture Notes
- `resolve_variant(mode, model_variant)` in `model_manager.py` always picks the correct model type for the mode — the explicit `model_variant` only influences the size (1.7b/0.6b)
- `voice=""` must be passed for `voice_design` and `voice_clone` modes (mlx-audio requires it as positional arg but ignores it)
- All SQLite history persistence is in `app/services/history_store.py`
- Progress SSE events: `status` (text), `progress` (float 0–1), `completed`, `error`
