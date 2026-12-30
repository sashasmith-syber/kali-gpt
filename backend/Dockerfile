FROM kalilinux/kali-rolling:latest

# Set working directory
WORKDIR /app

# Update and install Python, venv, and security tools (Kali uses PEP 668 - use venv for pip)
RUN apt-get update && apt-get install -y \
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
    wireshark \
    sqlmap \
    metasploit-framework \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/*

# Create venv outside /app so bind-mounts don't wipe it
ENV VIRTUAL_ENV=/opt/venv
ENV PATH="$VIRTUAL_ENV/bin:$PATH"

# Install Python dependencies into the venv (Kali forbids system-wide pip install)
COPY requirements.txt .
RUN python3 -m venv "$VIRTUAL_ENV" && \
    pip install --no-cache-dir -r requirements.txt

# Copy application code
COPY . .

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

# Run the application with venv Python
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000", "--reload"]
