FROM python:3.12-slim
WORKDIR /app
RUN pip install --no-cache-dir streamlit==1.69.0 requests pypdf python-docx edge-tts==7.4.3 py3langid==0.4.0
COPY app.py .
EXPOSE 8501
CMD ["streamlit", "run", "app.py", \
     "--server.port=8501", "--server.address=0.0.0.0", \
     "--server.headless=true"]
