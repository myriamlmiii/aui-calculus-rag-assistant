FROM python:3.12-slim
WORKDIR /opt/demo
ENV PYTHONDONTWRITEBYTECODE=1
COPY course.py test_course.py demo.py evaluate.py fixture.json results.json test_demo.py inspect_case.py ./
USER 65534:65534
CMD ["python","demo.py"]
