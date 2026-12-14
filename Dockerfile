FROM python:3.12-slim-bookworm

ENV PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=on \
    PIP_ROOT_USER_ACTION=ignore \
    POETRY_VIRTUALENVS_IN_PROJECT=1 \
    POETRY_NO_INTERACTION=1 \
    PYTHONDONTWRITEBYTECODE=1

RUN pip install --no-cache-dir 'poetry>=2.0.0,<3.0.0'

WORKDIR /app

COPY pyproject.toml poetry.lock /app/
RUN poetry install --without dev --no-root --no-cache

COPY . /app

RUN chmod a+x /app/.venv/bin/ocean \
    && ln -sf /app/.venv/bin/ocean /usr/local/bin/ocean

CMD ["ocean", "sail"]
