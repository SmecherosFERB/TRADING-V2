.PHONY: dev backend frontend test build demo

dev:
	$(MAKE) -j2 backend frontend

backend:
	cd backend && uv run uvicorn app.api:create_app --factory --reload --port 8000

frontend:
	cd frontend && npm run dev

test:
	cd backend && uv run pytest -q
	cd frontend && npm test

build:
	cd frontend && npm run build

demo:
	cd backend && uv run python scripts/seed_demo.py --data-dir var-demo
	cd backend && TV2_DEMO=1 TV2_DATA_DIR=var-demo TV2_STATIC_DIR=../frontend/dist uv run uvicorn app.api:create_app --factory --port 8000
