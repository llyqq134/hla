FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY ./cache-app/cache-app.py ./ 
COPY worker/ ./worker/ 
COPY ./shared/ ./shared
COPY ./recommendation/ ./recommendation/

EXPOSE 8000

CMD ["gunicorn", "--threads", "32", "--bind", "0.0.0.0:8000", "cache-app:app"]
