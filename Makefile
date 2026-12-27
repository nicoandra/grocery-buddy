PYTHON ?= .venv/bin/python
GROCERY ?= .venv/bin/grocery
DB_PATH ?= .local/metro-monitor.sqlite3

.DEFAULT_GOAL := help
.PHONY: help install test-deps test test-storage check-metro-fixtures monitor-seed-fixtures monitor-list monitor-history monitor-api monitor-api-stop wishlist-api monitor-refresh metro-login-profile metro-session-check

help:
	@printf '%s\n' \
	  'Grocery development guide' \
	  '' \
	  'Quick start (use separate terminals for the APIs and UI):' \
	  '  1. Install the app and Metro dependencies: make install' \
	  '  2. Optional: log in to Metro with make metro-login-profile, then refresh with make monitor-refresh.' \
	  '     The refresh is an explicit live Metro refresh and prompts [y/N].' \
	  '  3. Start each API in a separate terminal:' \
	  '     make monitor-api -> http://127.0.0.1:8765' \
	  '     make wishlist-api -> http://127.0.0.1:8766 (wishlist/simulated-cart API)' \
	  '  4. Start the UI: npm --prefix web run dev' \
	  '     Open http://127.0.0.1:5173/product-explorer (web UI requires Node >=22.13).' \
	  '  Stop foreground services with Ctrl-C; stop the managed monitor server with make monitor-api-stop.' \
	  '' \
	  'Other commands:' \
	  '  make help                  Print this guide.' \
	  '  Testing: make test-deps installs pytest; make test runs all tests; make test-storage runs storage tests.' \
	  '  Fixtures: make check-metro-fixtures validates JSON; make monitor-seed-fixtures seeds the local database.' \
	  '  Monitor: make monitor-list lists products; make monitor-history PRODUCT_CODE=<code> shows price history.' \
	  '  Metro: make metro-session-check confirms and checks the dedicated session.' \
	  '  Set DB_PATH=<path> to use a different local monitor database.'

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

monitor-api:
	$(PYTHON) -m grocery.monitor_api --db "$(DB_PATH)" --port 8765 --allow-origin http://127.0.0.1:5173 --control-socket ".local/monitor-api-control.sock"

monitor-api-stop:
	@$(PYTHON) -c 'from grocery.monitor_api import request_shutdown; request_shutdown(".local/monitor-api-control.sock")'
	@echo "Shutdown request acknowledged for the managed monitor API."

wishlist-api:
	$(PYTHON) -m grocery.wishlist_api --db "$(DB_PATH)"

monitor-refresh:
	@set -eu; \
	printf 'Refresh Metro data using the dedicated session? [y/N] '; \
	IFS= read -r confirmation || confirmation=; \
	case "$$confirmation" in y|Y) ;; *) echo "Cancelled." >&2; exit 1 ;; esac; \
	cookies_file="$${METRO_COOKIES_FILE-$${HOME}/.config/grocery-metro-test/cookies.json}"; \
	test -s "$$cookies_file" || { echo "Dedicated Metro cookie file is missing or empty; run make metro-login-profile first." >&2; exit 2; }; \
	cookie_sha="$$(shasum -a 256 "$$cookies_file" | awk '{print $$1}')"; \
	METRO_COOKIES_FILE="$$cookies_file" \
	METRO_TEST_SESSION_CONFIRMED_FOR="$$cookies_file" \
	METRO_TEST_SESSION_CONFIRMED_SHA256="$$cookie_sha" \
	METRO_BANNER=metro METRO_LANGUAGE=fr \
	$(PYTHON) -m grocery.monitor_refresh --db "$(DB_PATH)"

metro-login-profile:
	@set -eu; \
	profile_dir="$${PROFILE_DIR-$${HOME}/Library/Application Support/Metro Grocery Profile}"; \
	cookies_file="$${METRO_COOKIES_FILE-$${HOME}/.config/grocery-metro-test/cookies.json}"; \
	test -n "$$profile_dir" || { echo "PROFILE_DIR must not be empty." >&2; exit 2; }; \
	test -n "$$cookies_file" || { echo "METRO_COOKIES_FILE must not be empty." >&2; exit 2; }; \
	METRO_BANNER=metro METRO_LANGUAGE=fr \
	$(PYTHON) -m grocery.metro_login_profile --profile-dir "$$profile_dir" --cookies-file "$$cookies_file"

metro-session-check:
	@set -eu; \
	printf 'Check Metro session using the dedicated session? [y/N] '; \
	IFS= read -r confirmation || confirmation=; \
	case "$$confirmation" in y|Y) ;; *) echo "Cancelled." >&2; exit 1 ;; esac; \
	cookies_file="$${METRO_COOKIES_FILE-$${HOME}/.config/grocery-metro-test/cookies.json}"; \
	test -s "$$cookies_file" || { echo "Dedicated Metro cookie file is missing or empty; run make metro-login-profile first." >&2; exit 2; }; \
	cookie_sha="$$(shasum -a 256 "$$cookies_file" | awk '{print $$1}')"; \
	METRO_COOKIES_FILE="$$cookies_file" \
	METRO_TEST_SESSION_CONFIRMED_FOR="$$cookies_file" \
	METRO_TEST_SESSION_CONFIRMED_SHA256="$$cookie_sha" \
	METRO_BANNER=metro METRO_LANGUAGE=fr \
	$(GROCERY) cart list metro --json
