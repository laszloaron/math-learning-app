# Sandbox image (docs/sandbox.md §8). Runs all LLM-written code; the container is the
# security boundary (X1). Manim CE is pinned to 0.22.x (docs/architecture.md §10).
FROM manimcommunity/manim:v0.22.1
USER root

# ffmpeg: needed for /video/assemble (concat). Since 0.19 Manim encodes through PyAV and
# doesn't need it, so the image may not ship it; install only if missing.
RUN command -v ffmpeg || (apt-get update && apt-get install -y --no-install-recommends ffmpeg && rm -rf /var/lib/apt/lists/*)
RUN apt-get update && apt-get install -y --no-install-recommends fonts-inter && rm -rf /var/lib/apt/lists/*

# fastapi, uvicorn, sympy, pydantic, python-multipart (hashes, from `uv export`; see pyproject.toml)
COPY requirements.lock /tmp/
RUN pip install --no-cache-dir --require-hashes -r /tmp/requirements.lock

COPY src/ /app/src/
COPY lesson/ /opt/lessonlib/lesson/
# Renders run with `python -I`, which ignores PYTHONPATH. A .pth file in site-packages is still
# read in isolated mode (only -S turns it off), so it makes `lesson` importable for the scenes.
RUN echo /opt/lessonlib > "$(python -c 'import sysconfig; print(sysconfig.get_paths()["purelib"])')/lesson.pth"

# TeX file access restricted (sandbox.md §5): no \write18, no reading/writing outside the run dir.
ENV PYTHONPATH=/app/src shell_escape=f openin_any=p openout_any=p PYTHONUNBUFFERED=1
WORKDIR /tmp
USER manimuser
# Build fails if LaTeX/dvisvgm/Cairo are broken. checkhealth exits 0 even when a check fails and
# ends with an interactive prompt (which aborts without stdin), so its output is checked instead.
RUN python -m manim checkhealth < /dev/null > /tmp/checkhealth.log 2>&1; \
    cat /tmp/checkhealth.log; grep -q "No problems detected" /tmp/checkhealth.log; \
    status=$?; rm -f /tmp/checkhealth.log; exit $status

EXPOSE 8000
CMD ["uvicorn", "sandbox.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
