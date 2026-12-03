FROM python:3.11-slim

RUN pip install --no-cache-dir kuksa-client==0.6.0 eclipse-zenoh==1.10.1
WORKDIR /app
COPY kuksa_to_zenoh.py zenoh_to_http.py /app/
ENV PYTHONUNBUFFERED=1
