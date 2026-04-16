from collections import defaultdict
from datetime import datetime
from typing import List, Dict, Any, Optional, Tuple
from concurrent.futures import ThreadPoolExecutor
import json
from ..core.server_schema import ServerStatusSchema, Config, Weights, StoredDataSchema, ServerSchema
from ..core.server_manager import ServerManager
from ..services.redis_keys import RedisKeys
from ..utils.redis_adapter import RedisAdapter
import redis


class LoadBalancer:
    """
    Intelligent server load balancer for BBB
    Features: Redis caching, real-time sync, weighted scoring
    Compatible: Django/FastAPI/Flask/Standalone
    """
    def __init__(self, servers: List[ServerSchema], redis_client: Optional[redis.Redis] = None):
        self.redis_adapter = RedisAdapter(redis_client=redis_client)
        self.redis_keys = RedisKeys
        self.config = Config()
        self.weights = Weights()
        self.server_manager = ServerManager(servers=servers, redis_client=self.redis_adapter)
        self.servers = servers

    def _get_online_class_check_threshold_sec(self):
        return self.config.online_class_check_threshold_sec

    def get_sorted_servers(
            self,
            servers: List[ServerSchema],
    ) -> List[Dict[str, Any]]:
        """
        Get servers sorted by load
        Returns top N servers based on config
        """
        if not servers:
            return []

        with ThreadPoolExecutor(max_workers=self.config.max_workers) as executor:
            results = list(executor.map(self.server_manager.get_server_load, servers))

        results.sort(
            key=lambda x: x.adjusted_score if x.adjusted_score >= 0 else float('inf')
        )
        return results

    def check_online_classes_stored_data(self):
        data = self.redis_adapter.scan_expected_classes()
        now_ts = datetime.now().timestamp()

        server_ids = [d.get('server_id') for d in data if d.get('server_id')]
        servers_map = {server.id: server for server in self.servers if server.id in server_ids}

        for d in data:
            if d.get("start_time", 0) + self._get_online_class_check_threshold_sec() < now_ts:
                server = servers_map.get(d.get('server_id'))
                if not server:
                    continue

                meeting_info = self.server_manager.get_server_load_for_meeting(server, d.get('online_class_id'))

                cache_key = self.redis_keys.online_class_expected(d.get('online_class_id'))
                if not meeting_info.get("found"):
                    self.redis_adapter.delete(cache_key)
                    continue

                updated_data = StoredDataSchema(
                    server_id=d.get('server_id'),
                    online_class_id=d.get('online_class_id'),
                    users_count=meeting_info.get("total_users"),
                    videos_count=meeting_info.get("total_videos"),
                    voices_count=meeting_info.get("total_voice"),
                    load=meeting_info.get("adjusted_score"),
                    start_time=d.get('start_time'),
                )
                self.redis_adapter.set(cache_key, updated_data.model_dump_json(), timeout=3600 * 12)

        for _, server in servers_map.items():
            server_all_meetings = self.server_manager.get_server_all_meetings(server)
            for meet in server_all_meetings:
                if not self.redis_adapter.check_meeting_exists(meet.online_class_id):
                    cache_key = self.redis_keys.check_meeting_exists(meet.online_class_id)
                    self.redis_adapter.set(cache_key, json.dumps(meet), timeout=3600 * 12)

    def _get_server_info_from_classes_expected_data(self, classes_info):
        servers_meetings = defaultdict(list)

        for d in classes_info:
            servers_meetings[d["server_id"]].append(d["online_class_id"])

        results = []
        servers_map = {s.id: s for s in self.servers}

        for server_id, meeting_ids in servers_meetings.items():
            server = servers_map.get(server_id)
            if not server:
                continue

            total_users, total_videos, total_voice, total_meetings = 0, 0, 0, 0

            for meeting_id in meeting_ids:
                meeting_info = self.server_manager.get_server_expected_load_for_meeting(server, meeting_id)
                if meeting_info.get("found"):
                    total_meetings += 1
                    total_users += meeting_info.get("total_users", 0)
                    total_videos += meeting_info.get("total_videos", 0)
                    total_voice += meeting_info.get("total_voice", 0)

            results.append(
                self.server_manager.create_status_dict(
                    server, available=True, found=True,
                    meetings=total_meetings,
                    users=total_users,
                    videos=total_videos,
                    voice=total_voice
                )
            )

        return results

    def sync_servers_load_service(self) -> List[ServerStatusSchema]:
        self.check_online_classes_stored_data()
        data = self.redis_adapter.scan_expected_classes()
        expected_data = self._get_server_info_from_classes_expected_data(data)

        servers_load: List[ServerStatusSchema] = self.server_manager.get_sorted_servers_load(self.servers)

        expected_map = {exp["id"]: exp for exp in expected_data}
        synced_data: List[ServerStatusSchema] = []

        for server_status in servers_load:
            server_id = server_status.id

            if server_id in expected_map:
                expected = expected_map[server_id]

                total_users = max(server_status.total_users, expected["total_users"])
                total_videos = max(server_status.total_videos, expected["total_videos"])
                total_voice = max(server_status.total_voice, expected["total_voice"])

                coeff = getattr(server_status, 'coefficient', 1.0)
                raw_score, adjusted_score = self.server_manager.calculate_score(
                    total_users, total_videos, total_voice, coeff
                )

                updated_status = ServerStatusSchema(
                    id=server_status.id,
                    url=server_status.url,
                    total_users=total_users,
                    total_videos=total_videos,
                    total_voice=total_voice,
                    coefficient=coeff,
                    raw_score=raw_score,
                    adjusted_score=adjusted_score,
                    available=True
                )
                synced_data.append(updated_status)
            else:
                synced_data.append(server_status)

        synced_data.sort(key=lambda x: x.adjusted_score if x.adjusted_score >= 0 else float('inf'))

        cache_key = self.redis_keys.servers_synced()
        self.redis_adapter.set(
            cache_key,
            json.dumps(synced_data),
            timeout=3600 * 2
        )
        return synced_data

    def _get_servers_loads_from_redis_or_bbb_service(self) -> Tuple[List[ServerStatusSchema], bool]:
        cache_key = self.redis_keys.servers_synced()
        value = self.redis_adapter.get(cache_key)

        server_loads: List[ServerStatusSchema] = []
        synced = False

        try:
            if value:
                data = json.loads(value)
                server_loads = [ServerStatusSchema(**item) for item in data]
        except Exception:
            pass

        if not server_loads:
            synced = True
            server_loads = self.sync_servers_load_service()

        data = self.redis_adapter.scan_expected_classes()
        expected_data = self._get_server_info_from_classes_expected_data(data)
        expected_map = {exp["id"]: exp for exp in expected_data}

        synced_data: List[ServerStatusSchema] = []
        for server_status in server_loads:
            server_id = server_status.id

            if server_id in expected_map:
                expected = expected_map[server_id]
                updated_status = ServerStatusSchema(
                    id=server_status.id,
                    url=server_status.url,
                    total_users=max(server_status.total_users, expected["total_users"]),
                    total_videos=max(server_status.total_videos, expected["total_videos"]),
                    total_voice=max(server_status.total_voice, expected["total_voice"]),
                    coefficient=server_status.coefficient or 1,
                    available=True,
                )

                raw_score, adjusted_score = self.server_manager.calculate_score(
                    updated_status.total_users,
                    updated_status.total_videos,
                    updated_status.total_voice,
                    updated_status.coeff
                )

                updated_status.raw_score = raw_score
                updated_status.adjusted_score = adjusted_score
                synced_data.append(updated_status)
            else:
                synced_data.append(server_status)

        synced_data.sort(key=lambda x: x.adjusted_score if x.adjusted_score >= 0 else float('inf'))
        return synced_data, synced

    def get_best_online_class_server_loads(self):
        server_loads, synced = self._get_servers_loads_from_redis_or_bbb_service()
        return server_loads, synced

    def get_best_online_class_server_by_synced_service(self):
        """Return first best server."""
        server_loads, _ = self._get_servers_loads_from_redis_or_bbb_service()
        return server_loads[0]
