# Argus Security SDK

A production-grade Python SDK for integrating Argus security services into your application.

## Features

- **Security at AI Speed**: Stop malicious intent before it reaches your core logic.
- **Zero Latency (Async Mode)**: Integrated non-blocking event ingestion ensures no performance impact.
- **Hybrid Security Model**: Choose between instant async ingestion or synchronous decision enforcement.
- **Production Grade**: Built-in circuit breaker, exponential backoff, and local event queuing.
- **Drop-in Middlewares**: First-class support for FastAPI, Flask, Django, and Starlette.

## Installation

```bash
# Basic installation
pip install argus

# With framework support
pip install argus[fastapi]    # FastAPI + Starlette
pip install argus[flask]     # Flask
pip install argus[django]    # Django
pip install argus[all]       # All frameworks
```

## Quick Start

### Manual Integration

```python
from argus import create_client, Decision

# Initialize client
client = create_client(
    api_key="your-api-key",
)

# Ingest an event
event = client.ingest({
    "event_type": "login",
    "user_id": "user123",
    "ip_address": "192.168.1.1",
    "status": "success"
})

# Get decision
decision = client.get_decision(event.id)

if decision.verdict == "block":
    print(f"Blocked: {decision.reason}")
else:
    print("Allowed")
```

### Async Usage

```python
import asyncio
from argus import create_client

async def main():
    client = create_client(api_key="your-api-key")
    
    # Async operations
    event = await client.aingest({
        "event_type": "login",
        "user_id": "user123",
    })
    
    decision = await client.aget_decision(event.id)
    print(f"Verdict: {decision.verdict}")
    
    await client.aclose()

asyncio.run(main())
```

## Middleware Integration

### FastAPI / Starlette

```python
from fastapi import FastAPI
from argus import create_client
from argus.middleware.fastapi import FastAPIMiddleware

app = FastAPI()

# Initialize client
client = create_client(api_key="your-api-key")

# Add middleware (async mode - non-blocking)
app.add_middleware(
    FastAPIMiddleware,
    client=client,
    mode="async"  # or "sync" to wait for decision
)

@app.get("/protected")
async def protected_route(request):
    # Access decision from request state
    decision = request.state.argus_decision
    return {"verdict": decision.verdict, "reason": decision.reason}
```

### Flask

```python
from flask import Flask
from argus import create_client
from argus.middleware.flask import FlaskMiddleware

app = Flask(__name__)

client = create_client(api_key="your-api-key")
middleware = FlaskMiddleware(app, client)

@app.route("/")
def hello():
    return "Hello World"
```

### Django

Add to `settings.py`:

```python
ARGUS_API_KEY = "your-api-key"
ARGUS_MODE = "async"  # or "sync"
ARGUS_EXCLUDE_PATHS = ["/health", "/admin"]

MIDDLEWARE = [
    ...
    'argus.middleware.django.DjangoMiddleware',
    ...
]
```

In views:

```python
def my_view(request):
    decision = request.argus_decision
    if decision.verdict == "block":
        return HttpResponseForbidden("Blocked")
    ...
```

### Starlette

```python
from starlette.applications import Starlette
from argus import create_client
from argus.middleware.starlette import StarletteMiddleware

app = Starlette()
client = create_client(api_key="your-api-key")

app.add_middleware(
    StarletteMiddleware,
    client=client,
    mode="async"
)
```

## Configuration Options

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `api_key` | string | (required) | Your Argus API Key |
| `timeout` | float | `30.0` | Request timeout in seconds |
| `max_retries` | int | `3` | Maximum retry attempts |
| `circuit_breaker_threshold` | int | `5` | Failures before circuit opens |
| `circuit_breaker_timeout` | float | `60.0` | Seconds before circuit resets |
| `max_connections` | int | `100` | HTTP connection pool size |
| `queue_size` | int | `1000` | Event queue size |

### MiddlewareConfig

```python
from argus.middleware.base import MiddlewareConfig

config = MiddlewareConfig(
    mode="async",                    # "sync", "async", or "hybrid"
    include_headers=True,            # Include request headers in events
    include_body=False,               # Include request body in events
    exclude_paths=["/health"],        # Paths to skip
    identity_header="X-User-ID",     # Header to extract user ID
)
```

## Error Handling

```python
from argus import (
    ArgusError,
    ArgusAuthenticationError,
    ArgusRateLimitError,
    ArgusTimeoutError,
    ArgusCircuitOpenError,
)

try:
    event = client.ingest({...})
except ArgusAuthenticationError as e:
    print(f"Invalid API key: {e}")
except ArgusRateLimitError as e:
    print(f"Rate limited, retry after {e.retry_after}s")
except ArgusCircuitOpenError as e:
    print(f"Service unavailable: {e}")
except ArgusError as e:
    print(f"Error: {e}")
```

## Production Considerations

### High Throughput

Use the event queue for high-throughput scenarios:

```python
# Queue events (non-blocking)
for request in incoming_requests:
    client.queue_event({
        "event_type": "request",
        "path": request.url,
    })

# Flush when convenient
events = client.flush_queue()
```

### Sync vs Async Mode

- **Async Mode** (Recommended): Events are queued and processed in the background. This ensures your application remains highly responsive. Security verdicts are available via request state for downstream visibility.
- **Sync Mode**: Use this when you need active enforcement. The middleware waits for a verdict before proceeding, allowing you to block suspicious requests before they reach your business logic.

## License

MIT
