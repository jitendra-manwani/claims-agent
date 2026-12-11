# =========================================================
# BASE IMAGE
# =========================================================

FROM python:3.11-slim


# =========================================================
# INSTALL LINUX DEPENDENCIES
# =========================================================
#
# mssql-python requires these libraries on Debian/Ubuntu.
#
# They are NOT Python packages.
# They must exist inside the Linux Docker container.

RUN apt-get update && \
    apt-get install -y --no-install-recommends \
        libltdl7 \
        libkrb5-3 \
        libgssapi-krb5-2 && \
    rm -rf /var/lib/apt/lists/*


# =========================================================
# APPLICATION DIRECTORY
# =========================================================

WORKDIR /app


# =========================================================
# INSTALL PYTHON DEPENDENCIES
# =========================================================

COPY requirements.txt .

RUN pip install --no-cache-dir -r requirements.txt


# =========================================================
# COPY APPLICATION
# =========================================================

COPY . .


# =========================================================
# EXPOSE FASTAPI PORT
# =========================================================

EXPOSE 8000


# =========================================================
# START FASTAPI
# =========================================================

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]