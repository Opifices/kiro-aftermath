FROM python:3.13-slim
WORKDIR /app
COPY pyproject.toml README.md LICENSE ./
COPY kiro_aftermath ./kiro_aftermath
RUN pip install --no-cache-dir '.[showcase]' && useradd --system --uid 10001 --create-home appuser
USER 10001
ENV SHOWCASE_BIND=0.0.0.0 PORT=8080 PYTHONUNBUFFERED=1
EXPOSE 8080
CMD ["kiro-aftermath-showcase"]
