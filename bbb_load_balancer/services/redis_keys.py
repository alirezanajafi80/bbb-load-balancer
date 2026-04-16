

class RedisKeys:
    """Redis key generator service"""

    PREFIX_ONLINE_CLASS = "online_class"
    PREFIX_SERVERS = "servers"

    @staticmethod
    def online_class_expected(class_id: int | str) -> str:
        """online_class_expected:123"""
        return f"{RedisKeys.PREFIX_ONLINE_CLASS}:expected:{class_id}"

    @staticmethod
    def servers_synced() -> str:
        """online_class:servers"""
        return f"{RedisKeys.PREFIX_ONLINE_CLASS}:{RedisKeys.PREFIX_SERVERS}"

    @staticmethod
    def bbb_response(url: str) -> str:
        """bbb_response:sha1_hash"""
        return f"bbb_response:{url}"

    @staticmethod
    def scan_pattern_expected() -> str:
        """Pattern for scanning expected classes"""
        return f"*{RedisKeys.PREFIX_ONLINE_CLASS}:expected:*"

    @staticmethod
    def check_meeting_exists(meeting_id: int | str) -> str:
        return f"online_class_expected:{meeting_id}"
