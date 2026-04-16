from datetime import datetime
from pydantic import BaseModel, Field, conint, confloat
from typing import Optional


class Weights(BaseModel):
    user_weight: conint(ge=0) = 1
    video_weight: conint(ge=0) = 5
    voice_weight: conint(ge=0) = 2


class Config(BaseModel):
    best_servers_count: conint(ge=1) = 3
    online_class_check_threshold_sec: conint(ge=60) = 600
    api_timeout: conint(ge=5) = 10
    cache_ttl: conint(ge=30) = 60
    sync_cache_ttl: conint(ge=300) = 7200
    expected_data_ttl: conint(ge=3600) = 43200
    max_workers: conint(ge=1) = 10


class ServerStatusSchema(BaseModel):
    id: int
    url: str
    coefficient: conint(ge=1) = 1
    available: bool = False
    total_users: int = 0
    total_videos: int = 0
    total_voice: int = 0
    raw_score: float = 0.0
    adjusted_score: float = 0.0
    meeting_id: Optional[str] = None
    found: Optional[bool] = None
    active_meetings: Optional[int] = None


class ExpectedClassData(BaseModel):
    server_id: int
    online_class_id: int
    users_count: int = 0
    videos_count: int = 0
    voices_count: int = 0
    load: float = 0.0
    start_time: float


class ServerSchema(BaseModel):
    id: int
    url: str
    secret_key: str


class StoredDataSchema(BaseModel):
    server_id: int
    online_class_id: int
    users_count: int
    videos_count: int = 0,
    voices_count:  int = 0,
    load: int
    start_time: float = datetime.now().timestamp()

