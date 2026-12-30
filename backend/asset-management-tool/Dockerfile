# pull official base image (same Alpine as postgres:18.7-alpine)
FROM python:3.14.11-alpine3.25

# set work directory
WORKDIR /asset-management-tool

# set environment variables
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

# install dependencies: all of them come as ready-built wheels, so no compilers are needed.
# requirement.txt is the hashed lock file generated from requirements.in.
COPY ./requirement.txt .
RUN pip install --no-cache-dir --require-hashes -r requirement.txt

# copy project
COPY . .
