# Dockerfile — the recipe Docker follows to BUILD an image of our app.
# Each instruction creates a cached "layer"; unchanged layers are reused on
# rebuild, so ordering matters for speed.

# 1. BASE IMAGE: start from an official Python. "slim" = a smaller Debian-based
#    image (less to download, smaller attack surface) that still has what we need.
FROM python:3.12-slim

# 2. WORKDIR: the directory inside the container where our code lives and where
#    subsequent commands run. Docker creates it if missing.
WORKDIR /app

# 3. Copy ONLY requirements first, then install. Why before the code? Docker
#    caches layers: as long as requirements.txt is unchanged, this expensive
#    pip-install layer is REUSED on rebuilds even when app code changes. Big
#    speed win. (--no-cache-dir keeps the image small by not storing pip's cache.)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 4. Now copy the rest of the application code (app/, alembic/, alembic.ini, ...).
#    This layer changes often, so it comes AFTER the rarely-changing deps layer.
COPY . .

# 5. Document that the app listens on 8000. (EXPOSE is informational; it doesn't
#    actually publish the port — compose does that.)
EXPOSE 8000

# 6. The default command when a container starts from this image.
#    --host 0.0.0.0 is ESSENTIAL: it tells uvicorn to accept connections from
#    OUTSIDE the container. Binding to 127.0.0.1 (the default) would only accept
#    connections from within the container itself — nobody could reach it. This
#    is the same "localhost = myself" idea you just learned, from the other side.
#    No --reload here: that's a dev-only convenience, not for a built image.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
