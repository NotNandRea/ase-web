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

# Where the installers put the tools inside this image.
# setup_default sources these values instead of its ${WORK_DIR}/tools defaults,
# because WORK_DIR is the job folder at run time.
ENV RISCV_TOOLCHAIN_PATH=/app/tools/riscv-toolchain/bin \
    GEM5_INSTALLATION_PATH=/app/tools/gem5/build/RISCV/gem5.opt \
    GEM5_SRC=/app/tools/gem5 \
    GEM5_SIMULATION_SCRIPT=./gem5/riscv_in_order_hen_patt.py

# /app: the backend import ("from ase_studio import backend").
# gem5/configs: the gem5 scripts import "common"
ENV PYTHONPATH=/app:/app/tools/gem5/configs \
    PYTHONUNBUFFERED=1

# Run as an unprivileged user, the code and tools stay owned by root.
# Jobs only write in /tmp, which is writable by everyone.
RUN useradd --create-home --uid 10001 --shell /bin/bash worker
USER worker

CMD ["python3", "services/worker/worker.py"]