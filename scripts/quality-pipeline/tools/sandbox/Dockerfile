# TPS Bench scorer sandbox (TB-33, design §3.4). Runs generated code with no network, read-only root,
# non-root user and tight limits (flags in eval.config.json "sandbox.docker_flags").
#   docker build -t tpsbench-sandbox:1.0 pipeline/tools/sandbox
# The base image is pinned by digest; numpy is the only extra package (the EvalPlus test harnesses need it).
FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016
RUN pip install --no-cache-dir numpy==2.2.6 && rm -rf /root/.cache
COPY harness.py /sandbox/harness.py
ENV PYTHONHASHSEED=0 PYTHONDONTWRITEBYTECODE=1
USER 65534:65534
WORKDIR /tmp
ENTRYPOINT ["python3", "-I", "/sandbox/harness.py"]
