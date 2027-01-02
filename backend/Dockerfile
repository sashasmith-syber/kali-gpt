FROM kalilinux/kali-rolling:latest

# Set working directory
WORKDIR /app

# Create non-root service user
RUN groupadd --system kaligpt && \
    useradd --system --gid kaligpt --create-home --shell /usr/sbin/nologin kaligpt

# Update and install Python, venv, and allowlisted defensive/auditing CLI tools
RUN apt-get update && apt-get install -y --no-install-recommends \
    python3 \
    python3-pip \
    python3-venv \
    libcap2-bin \
    nmap \
    nikto \
    dirb \
    gobuster \
    john \
    hydra \
    aircrack-ng \
    tshark \
    sqlmap \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/*

# Create venv and install Python dependencies (Kali uses PEP 668)
COPY requirements.txt .
RUN python3 -m venv "$VIRTUAL_ENV" && \
    pip install --no-cache-dir -r requirements.txt

# Copy application code and prepare writable data directory
COPY --chown=kaligpt:kaligpt . .
RUN mkdir -p /app/data && chown -R kaligpt:kaligpt /app/data /app/venv

# Run as unprivileged user
USER kaligpt

# Run as a non-root user. Raw-socket scans (nmap -sS, dumpcap/tshark) keep
# working because only those binaries get file capabilities, and compose
# drops every capability except NET_RAW/NET_ADMIN at the container level.
RUN useradd -m -s /bin/bash kaligpt \
    && setcap cap_net_raw,cap_net_admin+eip "$(command -v nmap)" \
    && (setcap cap_net_raw,cap_net_admin+eip "$(command -v dumpcap)" || true) \
    && mkdir -p /var/log/kaligpt /app/data \
    && chown -R kaligpt:kaligpt /app /opt/venv /var/log/kaligpt

USER kaligpt

# Expose port
EXPOSE 8000

# Run the application in production container mode
CMD ["/app/venv/bin/python", "-m", "uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
