FROM python:3.14.8-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /srv/backend
COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY config/password-policy.json /srv/config/password-policy.json
COPY backend/app ./app
COPY backend/alembic ./alembic
COPY backend/alembic.ini .
RUN mkdir -p /srv/backend/uploads && chown 10001:10001 /srv/backend/uploads
USER 10001:10001
CMD ["python", "-m", "app.serve"]
