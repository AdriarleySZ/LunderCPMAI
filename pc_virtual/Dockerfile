# PC virtual da LunderCode: uma área de trabalho Linux (Xfce) que abre no navegador do celular (noVNC), com a LunderCode dentro.
FROM debian:12-slim
ENV DEBIAN_FRONTEND=noninteractive LANG=C.UTF-8
RUN apt-get update && apt-get install -y --no-install-recommends \
      xfce4 xfce4-terminal dbus-x11 tigervnc-standalone-server novnc websockify \
      chromium python3 python3-venv python3-pip git ca-certificates curl procps fonts-noto-color-emoji \
    && rm -rf /var/lib/apt/lists/*
RUN useradd -m -s /bin/bash lundercode
USER lundercode
WORKDIR /home/lundercode/LunderCode
COPY --chown=lundercode:lundercode . /home/lundercode/LunderCode
RUN python3 -m venv /home/lundercode/venv && /home/lundercode/venv/bin/pip install --no-cache-dir -r requirements.txt
EXPOSE 6080
ENTRYPOINT ["bash", "/home/lundercode/LunderCode/pc_virtual/entrada.sh"]
