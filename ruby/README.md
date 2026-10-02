# Ruby Personal AI Assistant - Phase 1 Foundation

## Overview

Ruby is a personal AI assistant system built with a clean architecture separating concerns between:
- **Ruby Control Plane** - Application state, tasks, permissions, memory, events, devices, capabilities
- **Hermes Agent Runtime** - Agent execution (Phase 2 integration)
- **Nemotron Model** - Reasoning and understanding (via API)

## Architecture

```
┌─────────────────┐
│  Ruby Clients   │  (Web, Desktop, Android - future)
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│  Ruby Gateway   │  (Auth, Sessions, API, WebSocket, Device Identity)
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│ Ruby Control    │  (Tasks, Permissions, Memory, Events, Devices, Capabilities,
│ Plane           │   Notifications, Budgets, Audit)
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│  Hermes Agent   │  (Agent Runtime - Phase 2)
│  Runtime        │
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│   Nemotron      │  (Model - Reasoning/Planning)
└─────────────────┘
```

## Quick Start

### Prerequisites

- Python 3.11+
- PostgreSQL 16+
- Redis 7+
- Docker & Docker Compose (for local development)

### Local Development Setup

1. **Clone and navigate to the project:**
   ```bash
   cd ruby
   ```

2. **Start infrastructure:**
   ```bash
   docker-compose up -d
   ```

3. **Create virtual environment and install dependencies:**
   ```bash
   python -m venv venv
   source venv/bin/activate  # On Windows: venv\Scripts\activate
   pip install -r requirements.txt
   ```

4. **Configure environment:**
   ```bash
   cp .env.example .env
   # Edit .env with your settings
   ```

5. **Run database migrations:**
   ```bash
   alembic upgrade head
   ```

6. **Start the application:**
   ```bash
   python -m ruby.main
   ```

   The API will be available at `http://localhost:8000`
   - API Documentation: `http://localhost:8000/docs`
   - Health Check: `http://localhost:8000/health`

## Configuration

Key configuration files:
- `config/settings.yaml` - Main configuration
- `.env` - Environment-specific overrides

Important settings:
- `DATABASE_URL` - PostgreSQL connection
- `REDIS_URL` - Redis connection
- `AUTH_SECRET_KEY` - JWT signing key (change in production!)
- `MODEL_API_KEY` - Nemotron API key

## API Endpoints

### Authentication
- `POST /api/v1/auth/register` - Register new user
- `POST /api/v1/auth/login` - Login
- `POST /api/v1/auth/refresh` - Refresh access token
- `GET /api/v1/auth/me` - Get current user

### Tasks
- `POST /api/v1/tasks` - Create task
- `GET /api/v1/tasks` - List tasks
- `GET /api/v1/tasks/{task_id}` - Get task
- `PATCH /api/v1/tasks/{task_id}` - Update task (pending only)
- `POST /api/v1/tasks/{task_id}/cancel` - Cancel task
- `GET /api/v1/tasks/{task_id}/events` - Get task events
- `GET /api/v1/tasks/{task_id}/budget` - Get budget status

### Permissions
- `POST /api/v1/permissions/check` - Check permission
- `POST /api/v1/permissions/grant` - Grant permission (superuser)
- `DELETE /api/v1/permissions/revoke` - Revoke permission (superuser)
- `GET /api/v1/permissions` - List user permissions

### Capabilities
- `POST /api/v1/capabilities` - Register capability (superuser)
- `GET /api/v1/capabilities` - List capabilities
- `GET /api/v1/capabilities/{capability_id}` - Get capability
- `PATCH /api/v1/capabilities/{capability_id}` - Update capability (superuser)

### Devices
- `POST /api/v1/devices/register` - Register device
- `POST /api/v1/devices/authenticate` - Authenticate device
- `GET /api/v1/devices` - List devices
- `GET /api/v1/devices/{device_id}` - Get device
- `PATCH /api/v1/devices/{device_id}` - Update device
- `POST /api/v1/devices/{device_id}/revoke` - Revoke device

### Memory
- `POST /api/v1/memory` - Create memory
- `GET /api/v1/memory` - List memories
- `POST /api/v1/memory/search` - Search memories
- `GET /api/v1/memory/{memory_id}` - Get memory
- `PATCH /api/v1/memory/{memory_id}` - Update memory
- `DELETE /api/v1/memory/{memory_id}` - Delete memory
- `POST /api/v1/memory/context` - Build context

### Events
- `POST /api/v1/events` - Create event
- `GET /api/v1/events` - List events
- `GET /api/v1/events/{event_id}` - Get event

### Notifications
- `POST /api/v1/notifications` - Create notification
- `GET /api/v1/notifications` - List notifications
- `GET /api/v1/notifications/{notification_id}` - Get notification
- `PATCH /api/v1/notifications/{notification_id}` - Update notification
- `POST /api/v1/notifications/{notification_id}/read` - Mark as read
- `POST /api/v1/notifications/{notification_id}/dismiss` - Dismiss
- `POST /api/v1/notifications/read-all` - Mark all as read

## Testing

### Run all tests
```bash
pytest
```

### Run specific test categories
```bash
# Unit tests
pytest tests/unit

# Integration tests
pytest tests/integration

# End-to-end tests
pytest tests/e2e
```

### Test with coverage
```bash
pytest --cov=ruby --cov-report=html
```

## Project Structure

```
ruby/
├── app/
│   ├── api/           # API routes (organized by domain)
│   ├── auth/          # Authentication & authorization
│   ├── tasks/         # Task management
│   ├── permissions/   # Permission engine
│   ├── memory/        # Memory/context management
│   ├── capabilities/  # Capability registry
│   ├── devices/       # Device registry
│   ├── events/        # Event processing
│   └── notifications/ # Notification system
├── hermes/
│   ├── adapters/      # Hermes & Model integration
│   ├── config/        # Hermes configuration
│   └── skills/        # Hermes skills (future)
├── agents/
│   ├── desktop/       # Desktop agent (Phase 2)
│   └── android/       # Android agent (Phase 2)
├── workers/
│   ├── task_worker/   # Background task processing
│   └── event_worker/  # Background event processing
├── database/
│   ├── models/        # SQLAlchemy models
│   └── migrations/    # Alembic migrations
├── tests/
│   ├── unit/          # Unit tests
│   ├── integration/   # Integration tests
│   └── e2e/           # End-to-end tests
├── prompts/           # System prompts
├── config/            # Configuration
└── main.py            # Application entry point
```

## Key Concepts

### Task Lifecycle
```
PENDING → RUNNING → COMPLETED
    ↓         ↓
    ↓      PAUSED → RUNNING
    ↓         ↓
    ↓      FAILED → PENDING (retry)
    ↓
    └── CANCELLED
```

### Permission Actions
- `answer_only` - Model responses only
- `read_only` - Data retrieval
- `reversible_local_change` - Local modifications
- `external_action` - External API calls, side effects
- `prohibited` - Not allowed

### Memory Kinds
- `session` - Working context
- `durable` - Long-term user memory
- `project` - Project/task specific
- `preference` - User preferences
- `fact` - Learned facts
- `context` - Contextual information

## Development Guidelines

1. **Follow the architecture** - Keep modules decoupled
2. **Write tests first** - TDD approach
3. **No secrets in code** - Use environment variables
4. **Audit everything** - All state changes logged
5. **Validate input** - Pydantic models for all APIs
6. **Handle errors gracefully** - Structured error responses

## Phase 1 Status

✅ Implemented:
- User authentication (JWT)
- Task management with budgets
- Permission engine
- Capability registry
- Device registry
- Memory/context foundation
- Event system
- Notification system
- Audit logging
- Health checks
- Docker setup
- Comprehensive tests

## Phase 2 Readiness

The foundation is ready for:
- Hermes Agent Runtime integration
- Real model integration (Nemotron API)
- Desktop/Android agents
- Advanced capabilities (Shopify, Meta Ads, etc.)
- Voice integration
- Proactive notifications

## License

Proprietary - Ruby Personal AI Assistant