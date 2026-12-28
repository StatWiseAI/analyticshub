#!/usr/bin/env bash
cd "$(dirname "$0")"
[ -d .venv ] || python3 -m venv .venv
source .venv/bin/activate
[ -f .venv/.installed ] || { pip install --upgrade pip && pip install -r requirements.txt && touch .venv/.installed; }
[ -f .env ] || cp .env.example .env
exec gunicorn wsgi:app --workers 1 --threads 8 --bind 127.0.0.1:5000
