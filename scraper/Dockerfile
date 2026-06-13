# Use the newer Playwright base image that matches your Playwright Python package
FROM mcr.microsoft.com/playwright/python:v1.55.0-jammy

# Set working directory
WORKDIR /scraper

# Copy dependencies and install Python packages
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy the rest of your scraper code
COPY . .

# Start the consumer script
CMD ["python", "-u", "consumer.py"]
