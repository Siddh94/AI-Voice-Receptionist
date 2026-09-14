FROM python:3.11-slim

WORKDIR /app

# Install system audio dependencies for PyAudio / WebRTC
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    ffmpeg \
    libasound2-dev \
    portaudio19-dev \
    curl \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

EXPOSE 8000

# Default command runs the management API
CMD ["uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8000"]
