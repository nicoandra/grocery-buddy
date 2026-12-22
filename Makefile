PYTHON ?= .venv/bin/python
DB_PATH ?= .local/metro-monitor.sqlite3

.PHONY: install test-deps test test-storage check-metro-fixtures monitor-seed-fixtures monitor-list monitor-history monitor-refresh metro-login-profile

install:
	python3 -m venv .venv
	.venv/bin/python -m pip install -e '.[metro]'

test-deps:
	$(PYTHON) -m pip install 'pytest>=8'

test:
	$(PYTHON) -m pytest -q

test-storage:
	$(PYTHON) -m pytest tests/test_storage.py -q

check-metro-fixtures:
	@for fixture in tests/fixtures/metro_mcp/*.json; do $(PYTHON) -m json.tool "$$fixture" >/dev/null || exit; done
	@echo "Metro MCP fixtures are valid JSON."

monitor-seed-fixtures:
	@test ! -e "$(DB_PATH)" || { echo "Database already exists at $(DB_PATH); choose a new DB_PATH to avoid duplicate observations." >&2; exit 1; }
	@$(PYTHON) -c "import json,sys; from datetime import datetime; from pathlib import Path; from grocery.storage import SQLiteMonitorStore; root=Path('tests/fixtures/metro_mcp'); manifest=json.loads((root/'manifest.json').read_text(encoding='utf-8')); observed_at=datetime.fromisoformat(manifest['captured_at_utc']); store=SQLiteMonitorStore(sys.argv[1]); favorites=store.ingest_response('view_favorites',json.loads((root/'view_favorites.fr.json').read_text(encoding='utf-8')),observed_at=observed_at); purchased=store.ingest_response('view_purchased_products',json.loads((root/'view_purchased_products.page-1.fr.json').read_text(encoding='utf-8')),observed_at=observed_at); print(f'Seeded {favorites} favorites and {purchased} purchased products into {sys.argv[1]}')" "$(DB_PATH)"

monitor-list:
	@test -f "$(DB_PATH)" || { echo "No database at $(DB_PATH); run make monitor-refresh or make monitor-seed-fixtures first." >&2; exit 1; }
	@$(PYTHON) -c "import json,sys; from grocery.storage import SQLiteMonitorStore; print(json.dumps(SQLiteMonitorStore(sys.argv[1]).list_monitored_products(), indent=2, ensure_ascii=False))" "$(DB_PATH)"

monitor-history:
	@test -n "$(PRODUCT_CODE)" || { echo "Set PRODUCT_CODE=<Metro product code>." >&2; exit 2; }
	@test -f "$(DB_PATH)" || { echo "No database at $(DB_PATH); run make monitor-refresh or make monitor-seed-fixtures first." >&2; exit 1; }
	@$(PYTHON) -c "import json,sys; from grocery.storage import SQLiteMonitorStore; print(json.dumps(SQLiteMonitorStore(sys.argv[1]).price_history(sys.argv[2]), indent=2, ensure_ascii=False))" "$(DB_PATH)" "$(PRODUCT_CODE)"

monitor-refresh:
	$(PYTHON) -m grocery.monitor_refresh --db "$(DB_PATH)"

metro-login-profile:
	@test -n "$(PROFILE_DIR)" || { echo "Set PROFILE_DIR=<dedicated persistent Chrome profile directory>." >&2; exit 2; }
	@test -n "$(METRO_COOKIES_FILE)" || { echo "Set METRO_COOKIES_FILE to the dedicated Metro cookie file." >&2; exit 2; }
	$(PYTHON) -m grocery.metro_login_profile --profile-dir "$(PROFILE_DIR)" --cookies-file "$(METRO_COOKIES_FILE)"
