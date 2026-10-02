"""Ruby Redis Connection Management"""

import redis.asyncio as redis
from typing import Optional, Any
from contextlib import asynccontextmanager

from ruby.config.settings import get_settings


class RedisManager:
    """Manages Redis connections."""
    
    def __init__(self):
        self._client: Optional[redis.Redis] = None
        self._settings = get_settings()
    
    @property
    def client(self) -> redis.Redis:
        if self._client is None:
            self._client = redis.Redis(
                host=self._settings.redis.host,
                port=self._settings.redis.port,
                password=self._settings.redis.password,
                db=self._settings.redis.db,
                max_connections=self._settings.redis.max_connections,
                socket_timeout=self._settings.redis.socket_timeout,
                socket_connect_timeout=self._settings.redis.socket_connect_timeout,
                decode_responses=True,
            )
        return self._client
    
    async def close(self) -> None:
        """Close the Redis connection."""
        if self._client:
            await self._client.close()
            self._client = None
    
    async def ping(self) -> bool:
        """Check Redis connectivity."""
        try:
            return await self.client.ping()
        except Exception:
            return False
    
    # Key-value operations
    async def set(self, key: str, value: Any, expire: Optional[int] = None) -> bool:
        """Set a key-value pair with optional expiration."""
        return await self.client.set(key, value, ex=expire)
    
    async def get(self, key: str) -> Optional[str]:
        """Get a value by key."""
        return await self.client.get(key)
    
    async def delete(self, *keys: str) -> int:
        """Delete one or more keys."""
        return await self.client.delete(*keys)
    
    async def exists(self, key: str) -> bool:
        """Check if a key exists."""
        return await self.client.exists(key) > 0
    
    async def expire(self, key: str, seconds: int) -> bool:
        """Set expiration on a key."""
        return await self.client.expire(key, seconds)
    
    # Hash operations
    async def hset(self, name: str, key: str = None, value: Any = None, mapping: dict = None) -> int:
        """Set hash field(s)."""
        return await self.client.hset(name, key=key, value=value, mapping=mapping)
    
    async def hget(self, name: str, key: str) -> Optional[str]:
        """Get hash field."""
        return await self.client.hget(name, key)
    
    async def hgetall(self, name: str) -> dict:
        """Get all hash fields."""
        return await self.client.hgetall(name)
    
    async def hdel(self, name: str, *keys: str) -> int:
        """Delete hash fields."""
        return await self.client.hdel(name, *keys)
    
    # List operations
    async def lpush(self, name: str, *values: Any) -> int:
        """Push values to the left of a list."""
        return await self.client.lpush(name, *values)
    
    async def rpush(self, name: str, *values: Any) -> int:
        """Push values to the right of a list."""
        return await self.client.rpush(name, *values)
    
    async def lpop(self, name: str) -> Optional[str]:
        """Pop value from the left of a list."""
        return await self.client.lpop(name)
    
    async def rpop(self, name: str) -> Optional[str]:
        """Pop value from the right of a list."""
        return await self.client.rpop(name)
    
    async def lrange(self, name: str, start: int, end: int) -> list:
        """Get a range of values from a list."""
        return await self.client.lrange(name, start, end)
    
    async def llen(self, name: str) -> int:
        """Get list length."""
        return await self.client.llen(name)
    
    # Set operations
    async def sadd(self, name: str, *values: Any) -> int:
        """Add members to a set."""
        return await self.client.sadd(name, *values)
    
    async def srem(self, name: str, *values: Any) -> int:
        """Remove members from a set."""
        return await self.client.srem(name, *values)
    
    async def smembers(self, name: str) -> set:
        """Get all set members."""
        return await self.client.smembers(name)
    
    async def sismember(self, name: str, value: Any) -> bool:
        """Check if value is in set."""
        return await self.client.sismember(name, value)
    
    # Sorted set operations
    async def zadd(self, name: str, mapping: dict) -> int:
        """Add members to a sorted set."""
        return await self.client.zadd(name, mapping)
    
    async def zrange(self, name: str, start: int, end: int, withscores: bool = False) -> list:
        """Get a range of members from a sorted set."""
        return await self.client.zrange(name, start, end, withscores=withscores)
    
    async def zrem(self, name: str, *values: Any) -> int:
        """Remove members from a sorted set."""
        return await self.client.zrem(name, *values)
    
    # Pub/Sub
    @asynccontextmanager
    async def pubsub(self):
        """Get a pub/sub connection."""
        pubsub = self.client.pubsub()
        try:
            yield pubsub
        finally:
            await pubsub.close()
    
    async def publish(self, channel: str, message: Any) -> int:
        """Publish a message to a channel."""
        return await self.client.publish(channel, message)
    
    # Lock operations
    @asynccontextmanager
    async def lock(self, name: str, timeout: int = 10, blocking_timeout: int = 5):
        """Distributed lock."""
        lock = self.client.lock(name, timeout=timeout, blocking_timeout=blocking_timeout)
        acquired = await lock.acquire()
        try:
            yield acquired
        finally:
            if acquired:
                await lock.release()


# Global Redis manager instance
_redis_manager: Optional[RedisManager] = None


def get_redis_manager() -> RedisManager:
    """Get the global Redis manager instance."""
    global _redis_manager
    if _redis_manager is None:
        _redis_manager = RedisManager()
    return _redis_manager