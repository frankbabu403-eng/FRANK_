FROM python:3.11-slim
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg git gcc libc6-dev && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
RUN chmod -R a+rX /app
CMD ["python","service.py"]
