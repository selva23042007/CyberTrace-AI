# CyberTrace AI — AWS-Ready Infrastructure Skeleton

This directory reserves the infrastructure-as-code (IaC) layout for deploying CyberTrace AI to AWS in later stages.

> **Status:** Architectural blueprint only. No live AWS resources or Terraform modules are provisioned in Task 01.

## Target Production Topology

1. **Networking:** Amazon VPC with public subnets (ALB only), private application subnets (ECS Fargate tasks), and isolated data subnets (RDS PostgreSQL). Security groups enforce least-privilege egress and deny direct public access to RDS.
2. **Compute:**
   - `backend`: ECS Fargate service running the FastAPI Gunicorn/Uvicorn image behind an Application Load Balancer with TLS 1.3 (ACM).
   - `frontend`: Static Vite build deployed to private S3 + CloudFront (OAC) with strict CSP headers (or served via Nginx container during early staging).
3. **Database:** Amazon RDS for PostgreSQL 16 (Multi-AZ in production), automated backups, KMS encryption at rest, IAM DB auth or rotated Secrets Manager credentials.
4. **Evidence Storage:** Private Amazon S3 bucket with Versioning, Object Lock (WORM / Compliance mode for chain-of-custody), SSE-KMS encryption, and public access blocked.
5. **Secrets & Identity:** AWS Secrets Manager for `JWT_SECRET_KEY`, `DATABASE_URL`, and approved `LLM_API_KEY`; IAM Task Roles with least-privilege policies (no long-lived IAM keys).
6. **Observability:** CloudWatch Logs (structured JSON), CloudWatch Metrics/Alarms, AWS X-Ray / OpenTelemetry collector, AWS WAF in front of ALB/CloudFront.
7. **Database Migrations:** Dedicated one-shot ECS Fargate migration task executing `alembic upgrade head` in CI/CD prior to rolling out new backend revisions.
