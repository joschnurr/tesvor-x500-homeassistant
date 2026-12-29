# Karten-Writer für die WBR3-Variante als eigenes Image: paho-mqtt und das Skript sind eingebaut,
# der Container startet deshalb auch ohne Internet. Nur das Bauen (docker compose build) lädt aus dem Netz.
FROM python:3.12-alpine
RUN pip install --no-cache-dir paho-mqtt==1.6.1
COPY app/tesvor_map_writer.py /app/tesvor_map_writer.py
ENV PYTHONUNBUFFERED=1
CMD ["python", "/app/tesvor_map_writer.py"]
