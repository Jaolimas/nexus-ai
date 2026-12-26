# pg_dump e pg_restore da mesma versão do banco, mais o Python do sistema para o script.
FROM pgvector/pgvector:pg18@sha256:63e9cea029fb69c2afb405eadc3e39e40d0619028d7745d203c04fd3352d3f2d
RUN apt-get update && apt-get install -y --no-install-recommends python3 && rm -rf /var/lib/apt/lists/*
RUN useradd --uid 10001 --create-home nexus && install -d -o nexus -g nexus /backups /data/exports
COPY scripts/backup.py /app/backup.py
USER nexus
ENTRYPOINT ["python3", "/app/backup.py"]
CMD ["loop"]
