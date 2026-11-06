FROM debian:bookworm-slim@sha256:734a72b3d6142a71993b4bc580ca01d8ca687f77a2c422d96a961d3376b179bc
ENV DEBIAN_FRONTEND=noninteractive QT_QPA_PLATFORM=offscreen OMP_NUM_THREADS=1
RUN apt-get update && apt-get install -y --no-install-recommends openfoam freecad-python3 python3 python3-pip python3-numpy python3-scipy python3-pandas python3-matplotlib python3-yaml python3-pytest python3-venv ca-certificates && rm -rf /var/lib/apt/lists/*
ENV PYTHONPATH=/usr/lib/freecad-python3/lib:/work/src
WORKDIR /work
ENTRYPOINT ["/bin/bash", "-lc"]
