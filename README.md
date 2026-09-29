# E-Commerce Intelligence Platform

A cloud-ready, asynchronous e-commerce intelligence platform for collecting product reviews, processing them with background workers, extracting structured AI insights, and exposing the results through a secure multi-tenant API.

This project is intentionally designed as an end-to-end software engineering study covering **API design, databases, authentication, authorization, asynchronous processing, caching, observability, CI/CD, cloud deployment, and system design**.

---

## Project Vision

The platform allows authenticated users to create workspaces, add e-commerce products, launch asynchronous review analyses, collect reviews through browser automation, process those reviews with an LLM, and inspect historical insights through a secure API.

The project is not intended to be a simple CRUD application. Its main purpose is to explore how a production-oriented backend evolves from a modular application into a scalable cloud system.

### Core Capabilities

- Multi-tenant workspaces
- Product management
- Managed authentication
- Role-based authorization
- Asynchronous analysis jobs
- Product review collection with Playwright
- Structured LLM analysis
- PostgreSQL persistence
- Redis-backed queueing and caching
- Retry and failure handling
- Metrics, logging, and dashboards
- Dockerized local development
- CI/CD with GitHub Actions
- Deployment on Google Cloud Platform
- Load testing and architecture evaluation

---

# High-Level Architecture

The first production-oriented version uses a **modular monolith + asynchronous worker** architecture.

```text
                         Client
                           |
                           | HTTPS
                           v
                    +-------------+
                    |   FastAPI   |
                    |-------------|
                    | Auth        |
                    | Users       |
                    | Workspaces  |
                    | Products    |
                    | Analyses    |
                    | Insights    |
                    +------+------+
                           |
              +------------+------------+
              |            |            |
              v            v            v
         PostgreSQL      Redis      Object Storage
                           |
                           |
                       Task Queue
                           |
                           v
                    +-------------+
                    | Celery      |
                    | Workers     |
                    +------+------+
                           |
                  +--------+--------+
                  |                 |
                  v                 v
             Playwright            LLM
                  |                 |
                  +--------+--------+
                           |
                           v
                      PostgreSQL
```

## Why Not Microservices From Day One?

The project starts as a modular monolith because the first goal is to establish clear domain boundaries and understand where real scaling pressure appears.

Long-running work is separated from the API immediately through background workers.

Additional services will only be introduced later if independent scaling, deployment, reliability, or ownership requirements justify the extra complexity.

---

# Authentication and Authorization

Authentication and authorization are deliberately separated.

## Authentication — AuthN

Authentication answers:

> Who is the user?

Authentication will be handled by **Firebase Authentication / Google Cloud Identity Platform**.

The FastAPI backend verifies the incoming identity token and maps the external identity to an application user stored in PostgreSQL.

Application passwords are not stored in the project database.

## Authorization — AuthZ

Authorization answers:

> What is this user allowed to do?

Authorization is owned by the application and implemented through PostgreSQL-backed RBAC.

Initial roles:

- `OWNER`
- `ADMIN`
- `ANALYST`
- `VIEWER`

Example flow:

```text
Identity Token
      |
      v
FastAPI verifies identity
      |
      v
Application User
      |
      v
Workspace Membership
      |
      v
Role / Permission Check
      |
      v
Protected Resource
```

This also allows a single user to have different roles in different workspaces.

Example:

```text
User A

Workspace 1 -> OWNER
Workspace 2 -> ANALYST
Workspace 3 -> VIEWER
```

---

# Domain Model

```text
User
 |
 v
WorkspaceMember
 |
 v
Workspace
 |
 v
Product
 |
 v
AnalysisJob
 |
 +------> Review
 |
 +------> Insight
```

## Planned Core Tables

### `users`

- id
- identity_provider_uid
- email
- display_name
- created_at
- updated_at

### `workspaces`

- id
- name
- owner_id
- created_at
- updated_at

### `workspace_members`

- workspace_id
- user_id
- role
- created_at

### `products`

- id
- workspace_id
- name
- source_url
- source_platform
- created_at
- updated_at

### `analysis_jobs`

- id
- product_id
- requested_by
- status
- created_at
- started_at
- completed_at
- error_message

Possible job states:

```text
QUEUED
PROCESSING
COMPLETED
FAILED
```

### `reviews`

- id
- product_id
- external_id
- rating
- content
- author
- published_at
- collected_at

### `insights`

- id
- analysis_job_id
- review_id
- sentiment
- category
- summary
- confidence
- created_at

---

# Asynchronous Analysis Flow

Long-running scraping and LLM work must not block the HTTP request lifecycle.

```text
POST /analyses
      |
      v
Authenticate User
      |
      v
Authorize Workspace Access
      |
      v
Create AnalysisJob
      |
      v
Publish Background Task
      |
      v
Return HTTP 202
      |
      v
Celery Worker
      |
      +------> Playwright Scraper
      |
      +------> LLM Processing
      |
      v
Persist Reviews + Insights
      |
      v
COMPLETED / FAILED
```

Example request:

```http
POST /api/v1/products/{product_id}/analyses
Authorization: Bearer <identity-token>
```

Example response:

```json
{
  "analysis_id": "3b67cc25-8e49-49ca-8d46-fd731d594dad",
  "status": "QUEUED"
}
```

The client can later query the job state:

```http
GET /api/v1/analyses/{analysis_id}
```

Example completed response:

```json
{
  "analysis_id": "3b67cc25-8e49-49ca-8d46-fd731d594dad",
  "status": "COMPLETED",
  "reviews_processed": 248,
  "summary": {
    "positive": 0.68,
    "neutral": 0.17,
    "negative": 0.15
  }
}
```

---

# Planned API Surface

## Users

```http
GET /api/v1/users/me
```

## Workspaces

```http
POST   /api/v1/workspaces
GET    /api/v1/workspaces
GET    /api/v1/workspaces/{workspace_id}

POST   /api/v1/workspaces/{workspace_id}/members
GET    /api/v1/workspaces/{workspace_id}/members
PATCH  /api/v1/workspaces/{workspace_id}/members/{user_id}
DELETE /api/v1/workspaces/{workspace_id}/members/{user_id}
```

## Products

```http
POST   /api/v1/workspaces/{workspace_id}/products
GET    /api/v1/workspaces/{workspace_id}/products
GET    /api/v1/products/{product_id}
PATCH  /api/v1/products/{product_id}
DELETE /api/v1/products/{product_id}
```

## Analyses

```http
POST /api/v1/products/{product_id}/analyses
GET  /api/v1/products/{product_id}/analyses
GET  /api/v1/analyses/{analysis_id}
```

## Reviews and Insights

```http
GET /api/v1/products/{product_id}/reviews
GET /api/v1/products/{product_id}/insights
GET /api/v1/analyses/{analysis_id}/insights
```

---

# LLM Processing

Raw review text is converted into structured and validated output.

Example input:

```json
{
  "rating": 2,
  "review": "Battery dies after two hours of normal use."
}
```

Example output:

```json
{
  "sentiment": "negative",
  "category": "battery",
  "summary": "Customer reports poor battery life.",
  "confidence": 0.93
}
```

Pydantic schemas validate LLM output before persistence.

The processing layer will support:

- timeout handling
- retry policies
- exponential backoff
- malformed-output recovery
- rate-limit handling
- idempotent processing where possible

---

# Caching Strategy

Redis will initially serve two independent responsibilities:

1. Celery broker / task queue
2. Application cache

Example read path:

```text
GET /products/{id}/insights
          |
          v
        Redis
       /     \
     HIT     MISS
      |        |
      v        v
 Response   PostgreSQL
               |
               v
           Update Cache
               |
               v
            Response
```

Caching will be introduced only after the core data model and query patterns are stable.

---

# Google Cloud Target Architecture

The production target is **Google Cloud Platform**.

Planned services:

- **Cloud Run** — FastAPI deployment
- **Cloud SQL for PostgreSQL** — managed relational database
- **Memorystore for Redis** — managed Redis
- **Cloud Storage** — object storage
- **Firebase Authentication / Identity Platform** — authentication
- **Secret Manager** — secrets and credentials
- **Artifact Registry** — container images
- **Cloud Logging** — centralized application logs
- **Cloud Monitoring** — infrastructure and application metrics

Target cloud architecture:

```text
                         Internet
                            |
                            v
                       Cloud Run
                      FastAPI API
                            |
           +----------------+----------------+
           |                |                |
           v                v                v
       Cloud SQL       Memorystore      Cloud Storage
      PostgreSQL          Redis
                            |
                            v
                       Task Queue
                            |
                            v
                         Workers
                            |
                  +---------+---------+
                  |                   |
                  v                   v
              Playwright             LLM
```

A later architecture iteration will evaluate whether Celery + Redis should remain in production or be replaced by more cloud-native primitives such as:

- Google Cloud Tasks
- Pub/Sub

---

# Technology Stack

| Area | Technology |
| --- | --- |
| Backend | Python, FastAPI |
| Validation | Pydantic |
| ORM | SQLAlchemy |
| Migrations | Alembic |
| Database | PostgreSQL |
| Authentication | Firebase Authentication / Identity Platform |
| Authorization | Custom FastAPI RBAC + PostgreSQL |
| Async Jobs | Celery |
| Queue / Cache | Redis |
| Browser Automation | Playwright |
| AI | Structured LLM Outputs |
| Local Observability | Prometheus, Grafana |
| Cloud Observability | Cloud Monitoring, Cloud Logging |
| Containers | Docker, Docker Compose |
| CI/CD | GitHub Actions |
| Cloud | Google Cloud Platform |

---

# Proposed Project Structure

```text
src/
|
+-- api/
|   +-- main.py
|
+-- core/
|   +-- config.py
|   +-- security.py
|   +-- logging.py
|
+-- database/
|   +-- base.py
|   +-- session.py
|
+-- auth/
|   +-- dependencies.py
|   +-- service.py
|
+-- users/
|   +-- models.py
|   +-- schemas.py
|   +-- router.py
|   +-- service.py
|
+-- workspaces/
|   +-- models.py
|   +-- schemas.py
|   +-- router.py
|   +-- service.py
|
+-- products/
|   +-- models.py
|   +-- schemas.py
|   +-- router.py
|   +-- service.py
|
+-- analyses/
|   +-- models.py
|   +-- schemas.py
|   +-- router.py
|   +-- service.py
|
+-- reviews/
|   +-- models.py
|   +-- schemas.py
|   +-- router.py
|   +-- service.py
|
+-- insights/
|   +-- models.py
|   +-- schemas.py
|   +-- router.py
|   +-- service.py
|
+-- workers/
|   +-- celery_app.py
|   +-- tasks.py
|
+-- scraper/
|   +-- crawler.py
|
+-- llm/
    +-- client.py
    +-- analyzer.py
    +-- schemas.py
```

The exact structure may evolve as implementation reveals better boundaries.

---

# Development Roadmap

The roadmap is intentionally incremental.

Each week introduces one major engineering concern while keeping the system runnable.

---

## Week 1 — Backend Foundation & Local Infrastructure

### Goals

Establish a reproducible backend development environment.

### Tasks

- Refactor the existing FastAPI prototype into a modular project structure
- Add environment-based configuration
- Configure PostgreSQL
- Configure SQLAlchemy
- Add Alembic migrations
- Define database session lifecycle
- Add Dockerfile
- Build Docker Compose environment
- Improve `/health`
- Add structured logging
- Define basic development conventions

### Deliverable

A containerized FastAPI service connected to PostgreSQL with working migrations.

---

## Week 2 — Domain Modeling & REST API

### Goals

Build the core application domain before adding distributed infrastructure.

### Tasks

- Design `users`
- Design `workspaces`
- Design `workspace_members`
- Design `products`
- Define PK and FK relations
- Define constraints
- Add initial indexes
- Implement workspace CRUD
- Implement product CRUD
- Add Pydantic request/response schemas
- Add consistent API error handling
- Improve OpenAPI documentation

### Deliverable

A working PostgreSQL-backed REST API for the core business domain.

---

## Week 3 — Authentication

### Goals

Introduce managed identity without building password infrastructure ourselves.

### Tasks

- Configure Firebase Authentication / Identity Platform
- Implement FastAPI ID token verification
- Map external UID to application users
- Implement `current_user` dependency
- Protect authenticated endpoints
- Handle invalid tokens
- Handle expired tokens
- Synchronize basic profile data
- Document the authentication flow

### Deliverable

Authenticated FastAPI endpoints backed by a managed identity provider.

---

## Week 4 — Authorization & Multi-Tenant RBAC

### Goals

Implement application-owned access control.

### Tasks

- Define `OWNER`
- Define `ADMIN`
- Define `ANALYST`
- Define `VIEWER`
- Implement workspace membership checks
- Add reusable authorization dependencies
- Prevent cross-workspace access
- Protect product operations
- Protect workspace member operations
- Add authorization tests
- Document permission matrix

### Deliverable

A multi-tenant API with PostgreSQL-backed RBAC.

---

## Week 5 — Asynchronous Job Architecture

### Goals

Move long-running tasks outside the HTTP request lifecycle.

### Tasks

- Configure Redis
- Configure Celery
- Add worker container
- Create `analysis_jobs`
- Implement job state machine
- Create analysis endpoint
- Enqueue background tasks
- Return `202 Accepted`
- Implement analysis status endpoint
- Handle worker failures
- Introduce idempotency where practical

### Deliverable

Clients can start an analysis and track it while a worker processes the job asynchronously.

---

## Week 6 — Playwright Review Collection

### Goals

Connect real browser automation to the worker pipeline.

### Tasks

- Integrate Playwright
- Create scraper abstraction
- Support one e-commerce source first
- Extract review text
- Extract rating
- Normalize review data
- Persist reviews
- Prevent duplicate inserts
- Add scraper timeouts
- Add retry handling
- Store scraper failures in the job record

### Deliverable

Analysis jobs can collect and store real product reviews.

---

## Week 7 — LLM Insight Pipeline

### Goals

Transform raw reviews into structured intelligence.

### Tasks

- Create provider-independent LLM interface
- Define strict Pydantic output schemas
- Implement sentiment classification
- Implement issue/category extraction
- Generate concise summaries
- Persist insights
- Handle invalid LLM responses
- Add timeout handling
- Add exponential backoff
- Track request usage where available

### Deliverable

Collected reviews are automatically converted into validated structured insights.

---

## Week 8 — Reliability, Caching & API Hardening

### Goals

Improve performance and resilience.

### Tasks

- Introduce Redis caching
- Cache frequently requested insight results
- Define cache invalidation rules
- Review PostgreSQL indexes
- Add rate limiting
- Add request correlation IDs
- Improve exception handling
- Enforce service timeouts
- Review transaction boundaries
- Improve idempotency
- Review retry policies

### Deliverable

A more resilient API with measurable caching and safer failure handling.

---

## Week 9 — Testing & Quality Engineering

### Goals

Build confidence before cloud deployment.

### Tasks

- Add unit tests
- Add API integration tests
- Add authorization tests
- Add database integration tests
- Add worker tests
- Mock scraper dependencies
- Mock LLM dependencies
- Test failure scenarios
- Configure linting
- Configure formatting
- Configure static type checking

### Deliverable

A repeatable automated test suite covering critical paths.

---

## Week 10 — Observability

### Goals

Make system behavior measurable.

### Tasks

- Expose Prometheus metrics
- Measure API latency
- Measure HTTP error rate
- Measure analysis job duration
- Measure job failure rate
- Measure crawler execution time
- Measure LLM latency
- Track retries
- Track worker throughput
- Build Grafana dashboards
- Improve structured logging
- Correlate API requests and background jobs

### Deliverable

Dashboards and logs capable of explaining failures and bottlenecks.

---

## Week 11 — CI/CD & Container Delivery

### Goals

Automate quality gates and container delivery.

### Tasks

- Create GitHub Actions workflow
- Run linting on pull requests
- Run tests on pull requests
- Build Docker images
- Define image tagging strategy
- Configure Artifact Registry
- Add dependency scanning where practical
- Add image scanning where practical
- Integrate Secret Manager
- Document migration strategy
- Document rollback strategy

### Deliverable

Every change is automatically validated and deployable container images are produced consistently.

---

## Week 12 — Google Cloud Deployment

### Goals

Run the platform in a production-like GCP environment.

### Tasks

- Deploy FastAPI to Cloud Run
- Provision Cloud SQL PostgreSQL
- Configure secure database connectivity
- Provision Memorystore if Redis remains in production architecture
- Configure Identity Platform
- Configure Secret Manager
- Configure Artifact Registry
- Enable Cloud Logging
- Enable Cloud Monitoring
- Configure networking
- Configure IAM permissions
- Run production migrations
- Validate AuthN and AuthZ in production

### Deliverable

A secured, cloud-deployed API running on Google Cloud Platform.

---

## Week 13 — Load Testing & System Design Evaluation

### Goals

Measure the architecture instead of assuming it scales.

### Tasks

- Define realistic workload scenarios
- Run concurrent API tests
- Run concurrent analysis-job tests
- Measure queue growth
- Measure worker throughput
- Identify database bottlenecks
- Analyze connection pool behavior
- Measure cache hit ratio
- Test worker scaling
- Record bottlenecks
- Document scaling options

### Deliverable

A performance report explaining real bottlenecks and possible scaling strategies.

---

## Week 14 — Cloud-Native Architecture Iteration

### Goals

Revisit architectural decisions using measurements from the working system.

### Topics to Evaluate

- Celery + Redis vs Cloud Tasks
- Celery + Redis vs Pub/Sub
- Cloud Run worker scaling
- Separate scraping service
- Separate LLM processing service
- Dead-letter queues
- Event-driven architecture
- Database read replicas
- Partitioning strategies
- Distributed tracing
- API gateway requirements
- Frontend/dashboard deployment

### Deliverable

An Architecture Decision Record explaining what should stay together and what, if anything, should become an independent service.

---

# Engineering Principles

1. Start simple and evolve with evidence.
2. Keep the HTTP request lifecycle short.
3. Separate identity from business authorization.
4. Keep authorization decisions inside the application domain.
5. Persist background job state explicitly.
6. Make retryable tasks idempotent where possible.
7. Measure before optimizing.
8. Do not introduce microservices without a concrete reason.
9. Treat observability as part of the architecture.
10. Document important architectural decisions.

---

# Current Status

The repository is currently in the early implementation phase.

Existing functionality includes:

- FastAPI application bootstrap
- Health endpoint
- Initial crawler endpoint prototype

The architecture and roadmap above define the target direction for the next development iterations.

---

# Final Learning Outcome

By the end of the project, the system should demonstrate an end-to-end backend and cloud architecture connecting:

```text
REST API
   |
Authentication
   |
Authorization
   |
PostgreSQL
   |
Async Jobs
   |
Redis / Queue
   |
Workers
   |
Browser Automation
   |
LLM Processing
   |
Caching
   |
Observability
   |
Docker
   |
CI/CD
   |
Google Cloud
   |
Load Testing
   |
System Design
```

The final platform is intended to function both as an e-commerce intelligence product and as a practical study of modern backend, cloud, and distributed-system engineering.
