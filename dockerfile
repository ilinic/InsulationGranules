# Base image with CUDA runtime
FROM nvidia/cuda:12.1.0-runtime-ubuntu22.04

# Install BlazeDEM runtime dependencies, basic utilities, and Python + NumPy for in-container packing analysis
RUN apt-get update && apt-get install -y --no-install-recommends \
    libopenmpi-dev openmpi-bin libgomp1 \
    libgl1 libglu1-mesa freeglut3 libxi6 libxmu6 \
    ca-certificates curl unzip bash gettext-base \
    faketime python3 python3-numpy \
  && rm -rf /var/lib/apt/lists/*

# Install AWS CLI v2 (used for S3 / Cloudflare R2 access)
RUN curl -fsSL https://awscli.amazonaws.com/awscli-exe-linux-x86_64.zip -o /tmp/awscliv2.zip \
 && unzip -q /tmp/awscliv2.zip -d /tmp \
 && /tmp/aws/install \
 && rm -rf /tmp/aws /tmp/awscliv2.zip

# Copy the entire BlazeDEM directory (Dockerfile is inside it)
WORKDIR /opt/BlazeDEM
COPY . /opt/BlazeDEM

# Normalize line endings on shell/python scripts and make executables runnable
RUN sed -i 's/\r$//' /opt/BlazeDEM/bin/*.sh /opt/BlazeDEM/bin/*.py \
 && chmod +x /opt/BlazeDEM/bin/*.sh /opt/BlazeDEM/bin/*.py

# Entrypoint executes the full cloud pipeline for the list of projects
ENTRYPOINT ["/opt/BlazeDEM/bin/cloud_run_many.sh"]
