FROM python:3.12-slim-bookworm
WORKDIR /app

# Needed by OpenCV, which YOLO uses
RUN apt-get update && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
# Install PyTorch without graphics card support first. It is much smaller.
RUN pip install --no-cache-dir torch torchvision --index-url https://download.pytorch.org/whl/cpu \
 && pip install --no-cache-dir -r requirements.txt

COPY . .

# Zones, accounts and photos go to DATA_DIR. Connect a real disk there or they are lost on restart.
# Also set SECRET_KEY in your hosting settings, and HTTPS_ONLY=1 if the site uses https.
ENV DATA_DIR=/data
VOLUME /data

EXPOSE 7860
CMD ["sh", "-c", "uvicorn main:app --host 0.0.0.0 --port ${PORT:-7860}"]
