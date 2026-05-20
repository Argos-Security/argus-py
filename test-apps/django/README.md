# Django — minimal wiring example

Django requires a project structure (`manage.py`, `settings.py`, `urls.py`).
This folder shows the **two lines** you need in any Django project:

In `settings.py` add `'argos.middleware.django.DjangoMiddleware'` to your
`MIDDLEWARE` list, and add the API key:

```python
ARGOS_API_KEY = "argus_env_..."

MIDDLEWARE = [
    'argos.middleware.django.DjangoMiddleware',  # ← FIRST
    'django.middleware.security.SecurityMiddleware',
    # ...the rest of your stack
]
```

That's it. The middleware reads `ARGOS_API_KEY` from `settings`,
intercepts every request through Django's standard middleware chain, and
attaches the verdict to `request.META['ARGOS_VERDICT']`.

See `sdk/argus-py/src/argos/middleware/django.py` for the full source.
