FROM ubuntu:24.04

# The installers run apt non-interactively
ENV DEBIAN_FRONTEND=noninteractive

# What the installers expect to find but do not install themselves
RUN apt-get update \
    && apt-get install -y git sudo python3 python3-virtualenv software-properties-common ca-certificates \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Copy only what the installers read, so changing the application code later
# does not invalidate the cache and rebuild the toolchain and gem5
COPY ase_studio_branches.json ./
COPY utils/ ./utils/

# Build the RISC-V toolchain and gem5
RUN ./utils/installation.sh toolchain
RUN ./utils/installation.sh gem5

# What the worker needs
RUN apt-get update \
    && apt-get install -y make procps python3-venv \
    && rm -rf /var/lib/apt/lists/*

COPY services/worker/requirements.txt ./services/worker/requirements.txt

RUN python3 -m venv /opt/venv \
    && /opt/venv/bin/pip install --no-cache-dir -r services/worker/requirements.txt
ENV PATH=/opt/venv/bin:$PATH

# Files shared by every job workspace (services/worker/workspace.py links to them),
# the original backend and the worker code.
# The original setup_default replaces the copy rewritten by installation.sh, so
# the paths below can override its defaults.
COPY setup_default ./
COPY gem5/ ./gem5/
COPY programs/demo.mk ./programs/demo.mk
COPY ase_studio/ ./ase_studio/
COPY services/worker/*.py ./services/worker/

# /app: the backend import ("from ase_studio import backend").
# gem5/configs is added by setup_default through the job folder's tools link
ENV PYTHONPATH=/app \
    PYTHONUNBUFFERED=1

# Run as an unprivileged user, the code and tools stay owned by root.
# Jobs only write in /tmp, which is writable by everyone.
RUN useradd --create-home --uid 10001 --shell /bin/bash worker
USER worker

CMD ["python3", "services/worker/worker.py"]