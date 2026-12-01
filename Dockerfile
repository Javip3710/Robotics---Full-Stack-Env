FROM node:20-slim AS frontend
WORKDIR /app/frontend
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 APP_ENV=production DATA_DIR=/data \
    DATABASE_URL=sqlite:////data/frc_portal.db
WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY application.py ./
COPY backend ./backend
COPY --from=frontend /app/frontend/dist ./frontend/dist
RUN useradd -r app && mkdir /data && chown app /data
USER app
VOLUME /data
EXPOSE 8000
HEALTHCHECK CMD python -c "import urllib.request as u; u.urlopen('http://127.0.0.1:8000/api/health')"
# One worker: SQLite + db.create_all() at startup. Raise workers only with MySQL/Postgres.
CMD ["gunicorn", "-b", "0.0.0.0:8000", "-w", "1", "--threads", "4", "--access-logfile", "-", "application:app"]
