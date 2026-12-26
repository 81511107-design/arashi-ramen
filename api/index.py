"""Vercel Serverless WSGI 入口點."""

from app import create_app

app = create_app()
