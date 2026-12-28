# Database Migrations Guide (Alembic)

Alembic is the **sole authoritative schema management mechanism** for CyberTrace AI. Do not use `Base.metadata.create_all()` to initialize staging or production databases.

## Revision History

| Revision | Down Revision | Summary |
| --- | --- | --- |
| `0001_initial_foundation` | `None` | Initial 4 tables: `roles`, `users`, `user_roles`, `audit_logs` |
| `0002_enterprise_schema` | `0001_initial_foundation` | Adds 27 tables + extends `user_roles.assigned_by` and `audit_logs.case_id` (31 tables total) |

## Standard Commands

Always invoke via `python -m alembic` on Windows (avoids `alembic.exe` console shim issues inside paths containing spaces):

```powershell
cd backend

# Apply all pending migrations
.\.venv\Scripts\python.exe -m alembic upgrade head

# Check current applied revision
.\.venv\Scripts\python.exe -m alembic current

# View migration history
.\.venv\Scripts\python.exe -m alembic history --verbose

# Generate static PostgreSQL DDL for review (no live DB required)
.\.venv\Scripts\python.exe -m alembic upgrade head --sql

# Roll back Task 02 to Task 01 baseline (isolated dev/test ONLY!)
.\.venv\Scripts\python.exe -m alembic downgrade 0001_initial_foundation

# Create a new migration after modifying ORM models
.\.venv\Scripts\python.exe -m alembic revision --autogenerate -m "describe_change"
```

## Production Migration Procedure

1. Take an automated PostgreSQL snapshot/backup before applying schema changes.
2. Run `alembic upgrade head --sql` in CI/CD to review emitted PostgreSQL DDL (verify locks, indexes, and constraints).
3. Execute `alembic upgrade head` in a dedicated one-shot migration container (`migrate` service in `docker-compose.yml`, or ECS Fargate task in AWS) using the migrator DB role.
4. Roll out the new application revision only after migration exits `0`.
5. Never edit a migration file that has already been applied to shared environments — always create a new forward revision.
