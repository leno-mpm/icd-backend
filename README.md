# icd-backend

Backend + pipeline de datos del proyecto **Índice de Calidad Docente (ICD_v2)**.
El frontend (Angular) vive en el repo hermano `../icd-frontend`.

## Levantar todo el stack (Docker)

```bash
docker compose up -d
```

Esto levanta 3 servicios:

| Servicio | Puerto host | Qué es |
|---|---|---|
| `postgres` | 5433 | Base de datos (el 5432 puede estar ocupado por un Postgres nativo) |
| `backend` | 5172 | API .NET (aplica migraciones EF Core automáticamente al iniciar) |
| `frontend` | 4200 | Angular, build de producción servido por nginx |

Abre `http://localhost:4200`. El build del `backend`/`frontend` usa el
Dockerfile de cada proyecto — `docker compose build` para reconstruir tras
cambios de código.

El pipeline Python (`pipeline/`, ver su propio README) **no** está en el
compose todavía — corre aparte, por fuera de Docker, y escribe directo a la
misma Postgres (`localhost:5433` desde el host).

## Desarrollo local (sin Docker, hot-reload)

```bash
# Backend
cd src/Icd.Api && dotnet run --urls "http://localhost:5172"

# Frontend
cd ../icd-frontend && npx ng serve --port 4200
```

Con Postgres corriendo (Docker o nativo) en el puerto que indique
`ConnectionStrings:Default` de `appsettings.Development.json`.

## Estructura

- `pipeline/` — Python: scraper SAAC, encuestas sintéticas, NLP, ICU/TOPSIS,
  escritura a Postgres. Ver `pipeline/README.md`.
- `src/Icd.Api/` — .NET 10, EF Core + Npgsql, endpoints públicos (sin login,
  decisión tomada con el usuario) para materias/docentes/periodos/rankings.
