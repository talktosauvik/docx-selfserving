# Step 1: Use a lightweight official Python image
FROM python:3.11-slim

# Step 2: Set the working directory inside the container
WORKDIR /app

# Step 3: Copy your application files into the container
COPY . /app

# Step 4: Install Python dependencies
RUN pip install --upgrade pip
RUN pip install --no-cache-dir -r requirements.txt

# Step 5: Expose the port that Streamlit will run on
EXPOSE 8080

# IMPORTANT for Cloud Run: Streamlit must listen on 0.0.0.0
# Step 6: Set the default command to run your Streamlit app
CMD ["streamlit", "run", "app.py", "--server.port=8080", "--server.address=0.0.0.0"]
