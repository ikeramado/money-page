FROM python:3.12-slim
# Links the ghcr.io package to its repository, so the workflow's GITHUB_TOKEN may publish it.
LABEL org.opencontainers.image.source="https://github.com/ikeramado/money-page"
LABEL org.opencontainers.image.description="Money that slips away: an Open Collective money page"
ENV PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
COPY moneypage/ /app/moneypage/
RUN useradd --system --no-create-home --uid 10001 moneypage
USER moneypage
ENTRYPOINT ["python", "-m", "moneypage"]
CMD ["run", "--out", "/out"]
