# Base image: a slim Linux with Python 3.12 preinstalled
FROM python:3.12-slim

# Flush print/log output to the terminal immediately instead of buffering it
ENV PYTHONUNBUFFERED=1

# Working directory inside the container
WORKDIR /app

# Copy requirements.txt first and install dependencies. If dependencies haven't
# changed, Docker reuses this cached layer and rebuilds are much faster.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Then copy the rest of the code
COPY . .

# Start the Django dev server. 0.0.0.0 accepts requests from outside the
# container (i.e. your browser).
CMD ["python", "manage.py", "runserver", "0.0.0.0:8000"]
