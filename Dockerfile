FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml ./
COPY src ./src
RUN pip install --no-cache-dir . && mkdir -p /app/data && chown -R 10001:10001 /app/data
USER 10001:10001
CMD ["python", "-m", "clio"]
