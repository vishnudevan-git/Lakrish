# LaKrish Mart — Setup Guide

## Quick Start (any machine)

```bash
# 1. Clone the repo
git clone <repo-url> && cd lakrish-mart

# 2. Create virtual environment
python -m venv venv

# 3. Activate it
# Windows:
venv\Scripts\activate
# Linux/Mac:
source venv/bin/activate

# 4. Install dependencies
pip install -r requirements.txt

# 5. Create your .env file
cp .env.example .env
# Edit .env and set a real SECRET_KEY (see .env.example for instructions)

# 6. Run migrations
python manage.py migrate

# 7. Create superuser
python manage.py createsuperuser

# 8. Run the dev server
python manage.py runserver
```

## Production Deployment (AWS / Heroku / any cloud)

### Environment Variables
Set these in your cloud provider's config:
- `SECRET_KEY` — generate with: `python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"`
- `DEBUG=False`
- `ALLOWED_HOSTS=yourdomain.com`
- `DATABASE_URL=postgres://user:pass@host:5432/dbname`
- `TELEGRAM_BOT_TOKEN=your-token` (optional)

### Heroku
```bash
heroku create
heroku config:set SECRET_KEY=... DEBUG=False ALLOWED_HOSTS=your-app.herokuapp.com
git push heroku main
heroku run python manage.py migrate
heroku run python manage.py createsuperuser
```

### AWS (Elastic Beanstalk)
1. Install EB CLI: `pip install awsebcli`
2. `eb init -p python-3.11 lakrish-mart`
3. `eb create lakrish-mart-prod`
4. Set env vars: `eb setenv SECRET_KEY=... DEBUG=False DATABASE_URL=...`

### Docker
```dockerfile
FROM python:3.11-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
RUN python manage.py collectstatic --noinput
CMD ["gunicorn", "lakrish_mart.wsgi:application", "--bind", "0.0.0.0:8000"]
```

### GitHub Actions CI
The project includes no test suite yet. Add tests and a `.github/workflows/ci.yml` for automated checks.

## Static Files
In production, `whitenoise` serves static files. Run `python manage.py collectstatic` before deploying.

## Database
- Development: SQLite (default, zero config)
- Production: Set `DATABASE_URL` env var to use PostgreSQL
