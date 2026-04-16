from bbb_load_balancer.core.server_manager import ServerManager
from bbb_load_balancer.core.server_schema import ServerSchema
from bbb_load_balancer.services.load_balancer import LoadBalancer

servers = [ServerSchema(
    id=1,
    url="your-bbb-domain",
    secret_key="bbb-secret-key"
)]

# Use default redis client
balancer = LoadBalancer(servers=servers)
server_manager = ServerManager(servers=servers)

# Use your redis client
# balancer = LoadBalancer(servers=servers, redis_client=your_redis_client)
# server_manager = ServerManager(servers=servers, redis_client=your_redis_client)


# When create class before request to bbb server select best server from loaded in redis
best_server = balancer.get_best_online_class_server_by_synced_service()
server_manager.set_online_class_expected_data(best_server.id, online_class_id=123, users_count=50)

# Add this function in the job and call per 10 minutes for sync data on the redis
balancer.sync_servers_load_service()
loads = balancer.sync_servers_load_service()

print(f"Best server: {loads[0] if loads else 'None'} \n servers: {loads}")