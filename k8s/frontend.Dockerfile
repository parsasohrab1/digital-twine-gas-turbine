FROM public.ecr.aws/docker/library/python:3.11-slim
WORKDIR /srv/www
COPY frontend/dist/ ./
EXPOSE 8000
USER 10001:10001
CMD ["python", "-m", "http.server", "8000", "--bind", "0.0.0.0"]
