.PHONY: check backend-check frontend-check

check: backend-check frontend-check

backend-check:
	cd backend && python -m ruff check .
	cd backend && python -m mypy app
	cd backend && python -m pytest --cov=app

frontend-check:
	cd frontend && npm run lint
	cd frontend && npm run typecheck
	cd frontend && npm test
	cd frontend && npm run build
