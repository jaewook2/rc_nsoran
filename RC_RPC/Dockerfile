FROM python:3.10
WORKDIR /app
COPY . /app
RUN pip install grpcio grpcio-tools
CMD ["python3", "ho_client.py"]