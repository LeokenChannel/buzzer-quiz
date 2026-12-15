FROM python:3.12-slim
WORKDIR /app
COPY server.py icon-192.png icon-512.png ./
ENV PORT=8080
EXPOSE 8080
CMD ["python", "server.py"]
