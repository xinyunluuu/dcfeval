FROM texlive/texlive:latest-medium

RUN apt-get -o Acquire::Retries=2 update \
    && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
        asciinema libreoffice-calc python3-lxml python3-openpyxl tmux \
    && rm -rf /var/lib/apt/lists/*

ENV LANG=C.UTF-8 LC_ALL=C.UTF-8 TERM=xterm-256color
WORKDIR /app
