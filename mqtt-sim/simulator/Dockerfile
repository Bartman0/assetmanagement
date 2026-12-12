FROM python:3.12-slim

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY tokentap_sim ./tokentap_sim

RUN useradd --system --no-create-home sim
USER sim
ENV PYTHONUNBUFFERED=1
ENTRYPOINT ["python", "-m", "tokentap_sim"]
CMD ["live"]
