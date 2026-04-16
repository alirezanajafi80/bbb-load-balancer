import json
import os
import redis
from typing import Any, List, Dict, Optional, Union
from pydantic import ValidationError
from bbb_load_balancer.services.redis_keys import RedisKeys
from bbb_load_balancer.core.server_schema import ExpectedClassData


class RedisConfig:
    """Redis configuration from environment variables"""

    def __init__(self):
        self.host = os.getenv("REDIS_HOST", "localhost")
        self.port = int(os.getenv("REDIS_PORT", 6379))
        self.db = int(os.getenv("REDIS_DB", 0))
        self.password = os.getenv("REDIS_PASSWORD", None)
        self.redis_url = os.getenv("REDIS_URL", "")
        self.decode_responses = os.getenv("REDIS_DECODE_RESPONSES", "false").lower() == "true"


class RedisAdapter:
    """
    Simple Redis adapter that works with any Redis client.
    Developer can pass their own Redis client or let it create one.
    """

    def __init__(self, redis_client: Optional[redis.Redis] = None):
        """
        Initialize Redis adapter.

        Args:
            redis_client: Optional Redis client instance.
                        If not provided, creates one using environment variables.
        """
        self.keys = RedisKeys()
        self.config = RedisConfig()

        if redis_client:
            self.redis_client = redis_client
        else:
            self.redis_client = self._create_redis_client()

    def _create_redis_client(self) -> redis.Redis:
        """Create Redis client from environment variables"""
        if self.config.redis_url:
            return redis.Redis.from_url(
                self.config.redis_url,
                decode_responses=self.config.decode_responses
            )

        return redis.Redis(
            host=self.config.host,
            port=self.config.port,
            db=self.config.db,
            password=self.config.password,
            decode_responses=self.config.decode_responses
        )

    def get(self, key: str) -> Optional[bytes]:
        """Get value from Redis"""
        try:
            return self.redis_client.get(key)
        except Exception as e:
            print(f"Redis get error for key {key}: {e}")
            return None

    def set(self, key: str, value: Any, timeout: Optional[int] = None) -> bool:
        """
        Set value in Redis with optional timeout.
        Automatically converts dict/list to JSON.
        """
        try:
            # Convert to string/bytes
            if isinstance(value, (dict, list)):
                value = json.dumps(value)
            elif not isinstance(value, (str, bytes)):
                value = str(value)

            if timeout:
                return self.redis_client.setex(key, timeout, value)
            else:
                return self.redis_client.set(key, value)
        except Exception as e:
            print(f"Redis set error for key {key}: {e}")
            return False

    def delete(self, key: str) -> bool:
        """Delete key from Redis"""
        try:
            return self.redis_client.delete(key) > 0
        except Exception as e:
            print(f"Redis delete error for key {key}: {e}")
            return False

    def exists(self, key: str) -> bool:
        """Check if key exists"""
        try:
            return self.redis_client.exists(key) > 0
        except Exception as e:
            print(f"Redis exists error for key {key}: {e}")
            return False

    def expire(self, key: str, timeout: int) -> bool:
        """Set expiration on key"""
        try:
            return self.redis_client.expire(key, timeout)
        except Exception as e:
            print(f"Redis expire error for key {key}: {e}")
            return False

    def scan_iter(self, pattern: str, count: int = 100):
        """Iterate over keys matching pattern"""
        try:
            return self.redis_client.scan_iter(pattern, count=count)
        except Exception as e:
            print(f"Redis scan_iter error: {e}")
            return []

    def scan_expected_classes(self) -> List[Dict[str, Any]]:
        """Scan all expected online classes"""
        pattern = self.keys.scan_pattern_expected()
        results = []

        try:
            for key_bytes in self.scan_iter(pattern):
                key = key_bytes.decode() if isinstance(key_bytes, bytes) else key_bytes
                value = self.get(key)
                if not value:
                    continue

                try:
                    if isinstance(value, bytes):
                        value = value.decode('utf-8')
                    data = json.loads(value)
                    results.append({"key": key, **data})
                except (json.JSONDecodeError, UnicodeDecodeError) as e:
                    print(f"Error parsing value for key {key}: {e}")
                    continue
        except Exception as e:
            print(f"Error scanning expected classes: {e}")

        return results

    def get_expected_class(self, class_id: int) -> Optional[ExpectedClassData]:
        """Get expected class data as Pydantic model"""
        key = self.keys.online_class_expected(class_id)
        value = self.get(key)

        if not value:
            return None

        try:
            if isinstance(value, bytes):
                value = value.decode('utf-8')

            data = json.loads(value)
            return ExpectedClassData(**data)
        except (json.JSONDecodeError, ValidationError, AttributeError) as e:
            print(f"Error parsing expected class {class_id}: {e}")
            return None

    def set_expected_class(self, class_id: int, data: Dict, timeout: int = 43200) -> bool:
        """Set expected class data (default: 12 hours)"""
        key = self.keys.online_class_expected(class_id)
        return self.set(key, data, timeout)

    def delete_expected_class(self, class_id: int) -> bool:
        """Delete expected class data"""
        key = self.keys.online_class_expected(class_id)
        return self.delete(key)

    def get_synced_servers(self) -> Optional[List[Dict]]:
        """Get synced servers data"""
        key = self.keys.servers_synced()
        value = self.get(key)
        if not value:
            return None

        try:
            if isinstance(value, bytes):
                value = value.decode('utf-8')
            return json.loads(value)
        except (json.JSONDecodeError, AttributeError):
            return None

    def set_synced_servers(self, servers: List[Dict], timeout: int = 7200) -> bool:
        """Set synced servers data (default: 2 hours)"""
        key = self.keys.servers_synced()
        return self.set(key, servers, timeout)

    def check_meeting_exists(self, meeting_id) -> bool:
        key = self.keys.check_meeting_exists(meeting_id)
        return self.exists(key)
