FROM mcr.microsoft.com/playwright/python:v1.55.0-noble
WORKDIR /app
RUN pip install --no-cache-dir playwright==1.55.0
COPY scrape_adobe_fonts.py runner.py browse.py specimen_sets.py ./
EXPOSE 8080
CMD ["python", "-u", "runner.py", "serve"]
