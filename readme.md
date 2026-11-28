# Wasaya

> A safety check-in system designed around a simple question: **"Are you still here?"**

Wasaya allows a user to configure periodic check-ins and pre-prepare wishes. If the user stops responding and the configured grace period expires, Wasaya notifies selected emergency contacts. Once an emergency contact confirms, eligible wishes are prepared for delivery to the chosen recipients through the configured channels.

The project started as a backend MVP and evolved into a full application with a production-oriented infrastructure and deployment workflow.

---

## How Wasaya Works

The core lifecycle is:

```text
User configures check-in
        ↓
Wasaya sends a check-in
        ↓
User responds
        ↓
Next check-in is scheduled
```

If the user does not respond:

```text
Check-in sent
      ↓
Grace period expires
      ↓
Check-in EXPIRED
      ↓
Emergency contacts notified
      ↓
Emergency contact confirms
      ↓
Eligible wishes prepared for delivery
      ↓
Delivery worker sends the wishes
      ↓
Check-in cycle stops
```

The schedule is controlled by:

* **Check-in interval** — how often Wasaya asks
* **Check-in time** — the user's local starting time
* **Timezone** — timezone used for the schedule
* **Grace period** — how long an unanswered check-in remains valid
* **Emergency contacts** — people who can confirm a triggered emergency

After confirmation, each eligible wish creates a delivery record. A separate delivery worker processes pending delivery records through the configured channels (currently E-mail and WhatsApp).

---

## V1

The first version focuses on the complete check-in lifecycle rather than trying to implement every future Wasaya feature.

V1 includes:

* User registration and email verification
* Authentication using JWT stored in an HTTP-only cookie
* User check-in settings
* Timezone-aware scheduling
* Periodic check-in emails
* Check-in confirmation
* Grace-period expiration
* Emergency contact management
* Automatic alert emails
* Persistent scheduling state
* Docker-based local development
* AWS infrastructure
* Terraform infrastructure as code
* Ansible server provisioning
* GitLab-based application delivery

Additional V2 features currently under development:

* Wishes with attached media
* Media upload and storage (MinIO in development)
* Emergency confirmation by an emergency contact
* Delivery records and a delivery worker
* Email-delivered wishes
* WhatsApp-delivered wishes (in progress)

The detailed V1 behavior and implementation are documented in:

**[`docs/mvp-v1.1.md`](docs/mvp-v1.1.md)**

---

## Architecture

At the application level, Wasaya follows a layered structure:

```text
API
 ↓
Services
 ↓
Repositories
 ↓
Database
```

The backend is built with:

* **FastAPI**
* **SQLAlchemy 2.0**
* **MySQL**
* **Alembic**
* **Pydantic**

The main domain components are:

```text
User
 ├── UserSettings
 ├── EmergencyContacts
 ├── CheckinEvents
 ├── Wishes
 │    └── Media
 ├── EmergencyConfirmations
 └── Deliveries
```

The scheduler is responsible for creating check-ins, processing expired events, and processing pending deliveries.

Notification delivery is handled separately from the scheduling logic. Channels are isolated in their own sender components (`notification_service` for SMTP, `whatsapp_sender` for the Meta WhatsApp Cloud API), and the delivery worker marks each delivery with an explicit state.

---

## Infrastructure

Wasaya's infrastructure is built around AWS.

```text
                    Internet
                       │
                       ↓
                  Cloudflare
                       │
                       ↓
                      ALB
                       │
             ┌─────────┴─────────┐
             ↓                   ↓
        Frontend              Backend
                                │
                                ↓
                               RDS
                               
                         S3 ← Media
```

The infrastructure includes:

* VPC and networking
* Application Load Balancer
* EC2 / Auto Scaling
* RDS MySQL
* S3
* IAM
* AWS Systems Manager
* Cloudflare / DNS

Infrastructure is defined with **Terraform**, while server-level configuration is handled with **Ansible**.

More details:

**[`docs/infrastructure.md`](docs/infrastructure.md)**

---

## Development

### Requirements

* Python 3.12+
* MySQL
* MinIO (media storage in development)
* Docker / Docker Compose

### Run locally

Clone the repository:

```bash
git clone <repository-url>
cd wasaya
```

Create the environment file:

```bash
cp .env.example .env
```

Configure the database, SMTP settings, and application secrets.

Then run the development stack (backend, MySQL, and MinIO):

```bash
docker compose -f docker-compose.dev.yml up --build
```

The API will be available at:

```text
http://localhost:8000
```

Swagger documentation:

```text
http://localhost:8000/docs
```

---

## API

Main API areas:

| Area                     | Purpose                                         |
| ------------------------ | ----------------------------------------------- |
| `/auth`                  | Registration, login, logout, email verification |
| `/settings`              | Check-in configuration                          |
| `/contacts`              | Emergency contacts                              |
| `/checkin`               | Check-in confirmation                           |
| `/dashboard`             | Overview of the user's current state            |
| `/wishes`                | Wishes management                               |
| `/media`                 | Media upload and deletion                       |
| `/emergency-confirmations` | Emergency contact confirmation with a token  |

All endpoints are served under the `/api/v1` prefix. The emergency confirmation endpoint is token-based, so the emergency contact does not need an account.

The delivery worker is not an endpoint; it runs inside the backend process as a scheduled job alongside the check-in and expiration jobs.

Swagger provides the complete interactive API documentation.

---

## Repository Structure

```text
wasaya/
├── app/
│   ├── api/
│   │   └── v1/
│   ├── core/
│   ├── db/
│   ├── models/
│   ├── repositories/
│   ├── schemas/
│   ├── services/
│   ├── scheduler/
│   ├── utils/
│   └── main.py
│
├── alembic/
├── ansible/
├── k8s/
├── terraform/
├── docs/
│   ├── mvp-v1.1.md
│   └── infrastructure.md
│
├── docker-compose.dev.yml
├── docker-compose.prod.yml
├── Dockerfile
├── nginx.conf
├── requirements.txt
└── .env.example
```

---

## Engineering Approach

Wasaya was built incrementally.

The infrastructure and application were not designed once and left unchanged. They evolved as real problems appeared during development, deployment, scheduling, and testing.

Some of the important principles that shaped the project are:

* Keep scheduling state explicit.
* Separate scheduling from user activity.
* Separate expiration from notification delivery.
* Keep development isolated from production.
* Use infrastructure as code instead of relying on manual infrastructure.
* Separate infrastructure provisioning from server configuration.
* Build and run the application as containers.
* Keep application configuration and secrets outside the image.

The important engineering decisions and problems encountered during development are documented in the project history and source code rather than turning the README into a technical manual.

---

## Project Status

**MVP V1 — Completed**

The core Wasaya check-in lifecycle is implemented and tested:

```text
Signup
  ↓
Email Verification
  ↓
Login
  ↓
Configure Check-in
  ↓
Scheduled Check-in
  ↓
User Response
  ↓
Next Check-in
```

And the failure path:

```text
Scheduled Check-in
        ↓
No Response
        ↓
Grace Period Expires
        ↓
Alert Emergency Contacts
        ↓
Stop Check-in Cycle
```

**Current milestone — Wishes and Deliveries**

On top of the V1 check-in lifecycle, the current work covers preparing and delivering wishes:

```text
User creates wish with media
        ↓
Check-in expires
        ↓
Emergency contact confirms
        ↓
Eligible wishes → delivery records
        ↓
Delivery worker sends via configured channels
        (Email, and WhatsApp — in progress)
```

WhatsApp delivery through the Meta WhatsApp Cloud API is being completed and tested end-to-end with a real approved template.

---

## Documentation

* **[MVP V1](docs/mvp-v1.1.md)** — What Wasaya V1 does and how the core system works.
* **[Infrastructure](docs/infrastructure.md)** — AWS infrastructure, Terraform, Ansible, networking, and deployment environment.

---

## License

This project is currently under development.
