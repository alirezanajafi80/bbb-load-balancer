# BBB Load Balancer
A microservice library for Load Balancing BigBlueButton servers using Pydantic models and Redis caching.

---

## 🚀 Overview
BBB Load Balancer provides an efficient and modular approach to managing and distributing traffic across multiple BigBlueButton servers.

### Key Features
- ✅ Uses Pydantic models (ServerSchema) instead of Django ORM by default
- 🔄 Supports Django ORM optionally
- ⚡ High‑performance Redis caching
- 🧵 Thread-safe execution via ThreadPoolExecutor
- 📊 Real‑time sync between expected vs actual loads
- 🧱 Fully modular and object‑oriented
- 🧪 Designed for easy testing and continuous integration

---

## Installation
1. * To install the package from PyPI:
    Install with Python:
    ```bash
    pip install bbb-load-balancer

### 🔧 Redis Configuration
- The library reads Redis settings from environment variables.
- Supported Variables:
  - REDIS_HOST
  - REDIS_PORT
  - REDIS_DB
  - REDIS_PASSWORD
  - REDIS_URL (if provided, overrides all other settings)
  - REDIS_DECODE_RESPONSES (true/false)

---
### Example Usage (sample.py)