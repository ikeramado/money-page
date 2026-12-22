FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
COPY moneypage/ /app/moneypage/
RUN useradd --system --no-create-home --uid 10001 moneypage
USER moneypage
ENTRYPOINT ["python", "-m", "moneypage"]
CMD ["run", "--out", "/out"]
