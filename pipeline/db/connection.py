"""Conexion a la misma Postgres que migra EF Core (icd-backend/src/Icd.Api).
No usa un ORM aparte: son pocas tablas y upserts simples, SQLAlchemy seria
una dependencia de mas.
"""
from __future__ import annotations

import psycopg2

from config import DATABASE_URL


def conectar():
    return psycopg2.connect(DATABASE_URL)
