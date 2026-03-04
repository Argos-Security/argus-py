# Jidar Security SDK

A production-grade Python SDK for integrating Jidar security services into your application.

## Features

- **Security at AI Speed**: Stop malicious intent before it reaches your core logic.
- **Zero Latency (Async Mode)**: Integrated non-blocking event ingestion ensures no performance impact.
- **Hybrid Security Model**: Choose between instant async ingestion or synchronous decision enforcement.
- **Production Grade**: Built-in circuit breaker, exponential backoff, and local event queuing.
- **Drop-in Middlewares**: First-class support for FastAPI, Flask, Django, and Starlette.

## Installation

```bash
# Basic installation
pip install jidar

# With framework support
pip install jidar[fastapi]    # FastAPI + Starlette
pip install jidar[flask]     # Flask
pip install jidar[django]    # Django
pip install jidar[all]       # All frameworks
```

## Quick Start

### Manual Integration

```python
from jidar import create_client, Decision

# Initialize client
client = create_client(
    api_key="jidar_env_your_api_key",
    base_url="http://localhost:7656"  # or your production URL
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
from jidar import create_client

async def main():
    client = create_client(api_key="jidar_env_...")
    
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
from jidar import create_client, create_middleware

app = FastAPI()

# Initialize client
client = create_client(api_key="jidar_env_...")

# Add middleware (async mode - non-blocking)
app.add_middleware(
    create_middleware,
    client=client,
    mode="async"  # or "sync" to wait for decision
)

@app.get("/protected")
async def protected_route(request):
    # Access decision from headers
    verdict = request.headers.get("X-Jidar-Verdict")
    reason = request.headers.get("X-Jidar-Reason")
    return {"verdict": verdict, "reason": reason}
```

### Flask

```python
from flask import Flask
from jidar import create_client, create_middleware

app = Flask(__name__)

client = create_client(api_key="jidar_env_...")
app.wsgi_app = create_middleware(client, mode="async")(app.wsgi_app)

@app.route("/")
def hello():
    return "Hello World"
```

### Django

Add to `settings.py`:

```python
JIDAR_API_KEY = "jidar_env_your_api_key"
JIDAR_BASE_URL = "http://localhost:7656"
JIDAR_MODE = "async"  # or "sync"
JIDAR_EXCLUDE_PATHS = ["/health", "/admin"]

MIDDLEWARE = [
    ...
    'jidar.middleware.django.JidarMiddleware',
    ...
]
```

In views:

```python
def my_view(request):
    decision = request.jidar_decision
    if decision.verdict == "block":
        return HttpResponseForbidden("Blocked")
    ...
```

### Starlette

```python
from starlette.applications import Starlette
from jidar import create_client
from jidar.middleware.starlette import StarletteMiddleware

app = Starlette()
client = create_client(api_key="jidar_env_...")

app.add_middleware(
    StarletteMiddleware,
    client=client,
    mode="async"
)
```

## Configuration Options

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `api_key` | string | (required) | Your Jidar API Key |
| `base_url` | string | `http://localhost:7656` | Jidar API base URL |
| `timeout` | float | `30.0` | Request timeout in seconds |
| `max_retries` | int | `3` | Maximum retry attempts |
| `circuit_breaker_threshold` | int | `5` | Failures before circuit opens |
| `circuit_breaker_timeout` | float | `60.0` | Seconds before circuit resets |
| `max_connections` | int | `100` | HTTP connection pool size |
| `queue_size` | int | `1000` | Event queue size |

### MiddlewareConfig

```python
from jidar import MiddlewareConfig, create_middleware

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
from jidar import (
    JidarError,
    JidarAuthenticationError,
    JidarRateLimitError,
    JidarTimeoutError,
    JidarCircuitOpenError,
)

try:
    event = client.ingest({...})
except JidarAuthenticationError as e:
    print(f"Invalid API key: {e}")
except JidarRateLimitError as e:
    print(f"Rate limited, retry after {e.retry_after}s")
except JidarCircuitOpenError as e:
    print(f"Service unavailable: {e}")
except JidarError as e:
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

- **Async Mode** (Recommended): Events are queued and processed in the background. This ensures your application remains highly responsive. Security verdicts are available via request headers for downstream visibility.
- **Sync Mode**: Use this when you need active enforcement. The middleware waits for a Jidar verdict before proceeding, allowing you to block suspicious requests before they reach your business logic.

## License

MIT
