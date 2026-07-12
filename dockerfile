FROM postgres:16

# Install build dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    git \
    postgresql-server-dev-16 \
    ca-certificates \
    bison \
    flex \
    && rm -rf /var/lib/apt/lists/*

# Clone and compile pgSphere from official GitHub repository
RUN git config --global http.sslVerify false \
    && git clone --depth 1 https://github.com/postgrespro/pgsphere.git /tmp/pgsphere \
    && cd /tmp/pgsphere \
    && make USE_PGXS=1 USE_HEALPIX=0 \
    && make USE_PGXS=1 USE_HEALPIX=0 install \
    && rm -rf /tmp/pgsphere

# Purge build tools to keep image size small
RUN apt-get purge -y build-essential git postgresql-server-dev-16 ca-certificates bison flex \
    && apt-get autoremove -y

