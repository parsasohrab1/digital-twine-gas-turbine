FROM public.ecr.aws/docker/library/python:3.11-slim
WORKDIR /srv/www
COPY frontend/dist/ ./
COPY k8s/spa_server.py ./spa_server.py
EXPOSE 8000
USER 10001:10001
CMD ["python", "spa_server.py"]
