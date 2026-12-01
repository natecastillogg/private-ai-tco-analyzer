.PHONY: run test test-cov test-docker build up down logs restart

# ── Local dev ────────────────────────────────────────────────────────────────
# Run the app locally (requires packages from requirements.txt to be installed)
run:
	cd tco_app && streamlit run app.py

# Run the full test suite
test:
	PYTHONPATH=tco_app pytest tests/ -v

# Run tests with coverage report
test-cov:
	PYTHONPATH=tco_app pytest tests/ -v --tb=short --cov=tco_app --cov-report=term-missing

# Run the full test suite inside the Docker image (no local Python packages needed).
# tests/ isn't baked into the image, so it's mounted at /tests for this run only.
test-docker:
	docker compose run --rm -v "$(CURDIR)/tests:/tests" -e PYTHONPATH=/app platform-tco pytest /tests -v

# ── Docker ───────────────────────────────────────────────────────────────────
build:
	docker compose build

up:
	docker compose up -d

down:
	docker compose down

logs:
	docker compose logs -f platform-tco

restart:
	docker compose restart platform-tco

# Re-build and restart in one step (use after code changes)
deploy: build
	docker compose up -d
