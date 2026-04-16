import hashlib
import xml.etree.ElementTree as ET
from typing import Optional, Any
from bbb_load_balancer.core.server_schema import ServerSchema
from bbb_load_balancer.services.redis_keys import RedisKeys
import requests
from bbb_load_balancer.utils.redis_adapter import RedisAdapter
import redis


class BBBClient:
    """BigBlueButton API client with Redis caching"""
    def __init__(self, redis_client: Optional[redis.Redis] = None):
        self.redis_adapter = RedisAdapter(redis_client=redis_client)
        self.redis_keys = RedisKeys()

    def sha1_hash(self, text: str) -> str:
        return hashlib.sha1(text.encode('utf-8')).hexdigest()

    def get_xml_text(
            self,
            xml_root: ET.Element,
            tag_name: str,
            default: str = "0"
    ) -> str:
        element = xml_root.find(tag_name)
        return element.text if element is not None and element.text else default

    def call_api(self, server: ServerSchema, action: str) -> Optional[ET.Element]:
        secret_key = getattr(server, 'secret_key', server.get('secret_key'))
        server_url = getattr(server, 'url', server.get('url'))

        checksum = self.sha1_hash(f"{action}{secret_key}")
        url = f"{server_url}/bigbluebutton/api/{action}?checksum={checksum}"

        cache_key = self.redis_keys.bbb_response(url)
        cached_response = self.redis_adapter.get(cache_key)

        if cached_response:
            return ET.fromstring(cached_response)

        try:
            response = requests.get(url, timeout=10)
            response.raise_for_status()
            self.redis_adapter.set(cache_key, response.text, timeout=60)
            return ET.fromstring(response.text)
        except Exception as e:
            print(f"Error calling BBB API for server {url} - {action}: {e}")
            return None
