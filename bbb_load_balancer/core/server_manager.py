import hashlib
from datetime import datetime
from typing import Dict, List, Tuple, Optional, Any
from concurrent.futures import ThreadPoolExecutor
from .server_schema import ServerSchema, StoredDataSchema
from ..services.redis_keys import RedisKeys
from ..core.server_schema import (
    ServerStatusSchema, Weights, Config, ExpectedClassData
)
from bbb_load_balancer.utils.redis_adapter import RedisAdapter
from .bbb_client import BBBClient
import redis


class ServerManager:
    """
        Server load management with Redis caching and Pydantic models
        Compatible with Django/FastAPI/Flask
    """
    def __init__(self, servers: List[ServerSchema], redis_client: Optional[redis.Redis] = None):
        self.redis_adapter = RedisAdapter(redis_client=redis_client)
        self.redis_keys = RedisKeys
        self.weights = Weights()
        self.config = Config()
        self.bbb_client = BBBClient(redis_client=self.redis_adapter)
        self.servers = servers

    def sha1_hash(self, text: str) -> str:
        """Generate SHA1 hash for BBB API checksum"""
        return hashlib.sha1(text.encode('utf-8')).hexdigest()

    def calculate_score(
            self,
            users: int,
            videos: int,
            voice: int,
            coefficient: float
    ) -> Tuple[float, float]:
        """Calculate raw and adjusted score for server load"""
        raw_score = (
                users * self.weights.user_weight +
                videos * self.weights.video_weight +
                voice * self.weights.voice_weight
        )
        adjusted_score = raw_score / coefficient if coefficient > 0 else float('-inf')
        return raw_score, adjusted_score

    def create_status_dict(
            self,
            server: ServerSchema,
            available: bool = False,
            **kwargs
    ) -> ServerStatusSchema:
        """Create standardized server status dictionary"""
        coeff = getattr(server, 'coefficient', 1)

        users = kwargs.get('users', 0)
        videos = kwargs.get('videos', 0)
        voice = kwargs.get('voice', 0)

        raw_score, adjusted_score = self.calculate_score(users, videos, voice, coeff) if available else (0, float('-inf'))

        status = ServerStatusSchema(
            id=server.id,
            url=server.url,
            coefficient=coeff,
            available=available,
            total_users=users,
            total_videos=videos,
            total_voice=voice,
            raw_score=raw_score,
            adjusted_score=adjusted_score
        )

        meeting_id = kwargs.get('meeting_id')
        if meeting_id is not None:
            status.meeting_id = str(meeting_id)
            status.found = kwargs.get('found', False)
        else:
            status.active_meetings = kwargs.get('meetings', 0)

        return status

    def get_server_load(self, server: ServerSchema) -> ServerStatusSchema:
        """Get complete load information for a server"""
        xml_root = self.bbb_client.call_api(server, "getMeetings")

        if not xml_root or self.bbb_client.get_xml_text(xml_root, "returncode") != "SUCCESS":
            return self.create_status_dict(server)

        meetings = xml_root.findall(".//meeting")
        total_users = sum(int(self.bbb_client.get_xml_text(m, "participantCount")) for m in meetings)
        total_videos = sum(int(self.bbb_client.get_xml_text(m, "videoCount")) for m in meetings)
        total_voice = sum(int(self.bbb_client.get_xml_text(m, "voiceParticipantCount")) for m in meetings)

        return self.create_status_dict(
            server,
            available=True,
            meetings=len(meetings),
            users=total_users,
            videos=total_videos,
            voice=total_voice
        )

    def get_server_all_meetings(self, server):
        xml_root = self.bbb_client.call_api(server, "getMeetings")

        if xml_root is None or self.bbb_client.get_xml_text(xml_root, "returncode") != "SUCCESS":
            return []
        meeting_data = []
        for m in xml_root.findall(".//meeting"):
            meeting_id = self.bbb_client.get_xml_text(m, "meetingID")
            users = int(self.bbb_client.get_xml_text(m, "participantCount"))
            videos = int(self.bbb_client.get_xml_text(m, "videoCount"))
            voice = int(self.bbb_client.get_xml_text(m, "voiceParticipantCount"))

            meeting_data.append(
                StoredDataSchema(
                    server_id=server.id,
                    online_class_i= meeting_id,
                    users_count=users,
                    videos_count=videos,
                    voices_count=voice,
                    start_time=0
                )
            )
        return meeting_data

    def get_server_load_for_meeting(self, server: ServerSchema, meeting_id: str | int) -> Dict[str, Any]:
        """Get load info for specific meeting on server"""
        xml_root = self.bbb_client.call_api(server, "getMeetings")

        if not xml_root or self.bbb_client.get_xml_text(xml_root, "returncode") != "SUCCESS":
            return self.create_status_dict(server, meeting_id=str(meeting_id))

        meeting_id_str = str(meeting_id)
        for m in xml_root.findall(".//meeting"):
            if self.bbb_client.get_xml_text(m, "meetingID") == meeting_id_str:
                users = int(self.bbb_client.get_xml_text(m, "participantCount"))
                videos = int(self.bbb_client.get_xml_text(m, "videoCount"))
                voice = int(self.bbb_client.get_xml_text(m, "voiceParticipantCount"))
                return self.create_status_dict(
                    server,
                    available=True,
                    meeting_id=meeting_id_str,
                    found=True,
                    users=users,
                    videos=videos,
                    voice=voice
                )

        return self.create_status_dict(server, available=True, meeting_id=meeting_id_str, found=False)

    def get_sorted_servers_load(self, servers: List[ServerSchema]) -> List[ServerStatusSchema]:
        """Get sorted servers by load - Thread safe"""
        if not servers:
            return []

        with ThreadPoolExecutor(max_workers=self.config.max_workers) as executor:
            results = list(executor.map(self.get_server_load, servers))

        results.sort(
            key=lambda x: x.adjusted_score if x.adjusted_score >= 0 else float('inf')
        )
        return results

    def get_server_expected_load_for_meeting(
            self,
            server: ServerSchema,
            meeting_id: str | int,
    ) -> Dict[str, Any]:
        """Get expected load from Redis cache"""
        expected_data = self.redis_adapter.get_expected_class(int(meeting_id))

        if expected_data:
            return self.create_status_dict(
                server,
                available=True,
                meeting_id=str(meeting_id),
                found=True,
                users=expected_data.users_count,
                videos=expected_data.videos_count,
                voice=expected_data.voices_count
            )

        return self.create_status_dict(server, available=True, meeting_id=str(meeting_id), found=False)

    def set_online_class_expected_data(self, server, online_class_id, users_count):
        cache_key = self.redis_keys.online_class_expected(online_class_id)
        data = StoredDataSchema(
            server_id=server.id,
            online_class_id=online_class_id,
            users_count=users_count,
            videos_count=0,
            voices_count=0,
            load=users_count * self.weights.user_weigh,
            start_time=datetime.now().timestamp()
        )
        self.redis_adapter.set(cache_key, data.model_dump_json(), timeout=3600 * 12)


    def get_best_servers(self, servers: List[Any], count: int = 3) -> List[Dict[str, Any]]:
        """Get best N servers by load"""
        loads = self.get_sorted_servers_load(servers)
        return loads[:count]

    def is_server_available(self, server: ServerSchema) -> bool:
        """Quick availability check"""
        load = self.get_server_load(server)
        return load.available and load.adjusted_score >= 0

    def check_meeting_exists_from_redis(self, meeting_id) -> bool:
        """Check meeting until run in server."""
        cache_key = self.redis_keys.online_class_expected(meeting_id)
        value = self.redis_adapter.get(cache_key)
        return bool(value)