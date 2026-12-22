FROM debian:bookworm-slim@sha256:8fc23199a66929a35c183c2592c022cd5a99f07fd512fc0e1b9cee4b7329fe2c

# Keep the supervisor and UDP relay native ARM64. Only the vendor ARM HF
# executable uses Docker Desktop's existing ARM32 binfmt emulator. The
# compatibility allocator is loaded only by the vendor engine process.
RUN dpkg --add-architecture armhf && apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates iproute2 python3 socat libstdc++6:armhf libjemalloc2:armhf \
    && rm -rf /var/lib/apt/lists/*

ADD --checksum=sha256:ee7789f14ce012483ba24cffd8bdd341985abc925f49a114866ecb50bb59e83b \
    https://vpn.net/installers/logmein-hamachi_2.1.0.203-1_armhf.deb /tmp/hamachi.deb
RUN echo 'ee7789f14ce012483ba24cffd8bdd341985abc925f49a114866ecb50bb59e83b  /tmp/hamachi.deb' | sha256sum -c - \
    && dpkg-deb -x /tmp/hamachi.deb / \
    && ln -s /opt/logmein-hamachi/bin/hamachid /usr/bin/hamachi \
    && rm /tmp/hamachi.deb \
    && mkdir -p /var/lib/logmein-hamachi /app

# Extracting the vendor package avoids its post-install script starting a VPN
# daemon or generating a shared identity while the image is being built.
COPY app/ /app/
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
ENTRYPOINT ["python3", "/app/entrypoint.py"]
