# LaKrish Mart — Complete Documentation Index

## Quick Start
```bash
# Install dependencies
pip install -r requirements.txt

# Setup environment
cp .env.example .env  # edit SECRET_KEY

# Database
python manage.py migrate

# Compile translations
python compile_messages.py

# Run
python manage.py runserver 0.0.0.0:8000
```

**Default credentials:** admin / admin123  
**Admin panel:** http://127.0.0.1:8000/admin-panel/dashboard/

---

## Documentation Files

| File | Purpose |
|------|---------|
| `01_WHAT_IS_LAKRISH_MART.md` | Business overview & roles |
| `02_HOW_IT_WORKS_USER_FLOWS.md` | User journeys end-to-end |
| `03_WEBSITE_PAGES_AND_FEATURES.md` | All pages & features |
| `04_DATABASE_EXPLAINED.md` | Original DB design |
| `05_FOLDER_AND_FILE_GUIDE.md` | Project structure |
| `06_TECH_STACK_AND_CONCEPTS.md` | Tech choices |
| `07_QUICK_REFERENCE_AND_CREDENTIALS.md` | Credentials & shortcuts |
| `08_FEATURES_ADDED.md` | All features added post-initial build |
| `09_MODELS_REFERENCE.md` | All model fields |
| `10_URL_REFERENCE.md` | All URLs |
| `11_REBUILD_GUIDE.md` | **Complete rebuild guide for AI/developer** |

## AI Steering Files (`.kiro/steering/`)
Load on-demand to save credits:
- `project-overview.md` — auto-loaded every session
- `models-and-urls.md` — `#models-and-urls` in chat
- `coding-conventions.md` — `#coding-conventions` in chat
- `common-tasks.md` — `#common-tasks` in chat
