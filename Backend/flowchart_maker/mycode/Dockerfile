FROM python:3.13-slim

# No compilers needed: every package in requirements.txt is a prebuilt wheel or pure Python.
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# Dependencies first: this layer is only rebuilt when the lock file changes.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# The app needs no privileges, so it runs as its own user, with one folder it may write to
# (the charts). HF Spaces run the container as user 1000, which is why that id.
RUN useradd --create-home --uid 1000 appuser \
    && mkdir -p /data/flowcharts \
    && chown -R appuser /data
USER appuser
ENV FLOWCHART_DIR=/data/flowcharts

EXPOSE 7860

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "7860"]
