FROM python:3.11-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 HOME=/tmp
WORKDIR /app
COPY pyproject.toml README.md LICENSE ./
COPY src/flowpilot/ src/flowpilot/
RUN python -m pip install --no-cache-dir . && python -m pip check \
    && mkdir /data && chown 10001:10001 /data
USER 10001:10001
ENTRYPOINT ["python", "-m", "flowpilot"]
CMD ["serve", "--team", "--data-dir", "/data"]
