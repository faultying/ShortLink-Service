import hashlib
import math
from typing import Optional
import logging

logger = logging.getLogger(__name__)


class BloomFilter:
    def __init__(
        self,
        redis_client=None,
        key_prefix: str = "bloom:shortlink",
        expected_items: int = 1000000,
        false_positive_rate: float = 0.001
    ):
        self.redis = redis_client
        self.key_prefix = key_prefix
        
        self.m = self._calculate_size(expected_items, false_positive_rate)
        self.k = self._calculate_hashes(expected_items, self.m)

    def _calculate_size(self, n: int, p: float) -> int:
        return int(-(n * math.log(p)) / (math.log(2) ** 2))

    def _calculate_hashes(self, n: int, m: int) -> int:
        return int((m / n) * math.log(2))

    def _get_hash_values(self, item: str) -> list[int]:
        hash_values = []
        for i in range(self.k):
            h = hashlib.sha256(f"{item}{i}".encode()).hexdigest()
            hash_values.append(int(h, 16) % self.m)
        return hash_values

    async def add(self, item: str) -> None:
        hash_values = self._get_hash_values(item)
        if self.redis:
            pipe = self.redis.pipeline()
            for h in hash_values:
                pipe.setbit(self.key_prefix, h, 1)
            await pipe.execute()
            logger.info(f"[BloomFilter] Added item: {item}, bit_count: {len(hash_values)}")
        else:
            logger.warning(f"[BloomFilter] Redis not available, skipping add: {item}")

    async def contains(self, item: str) -> bool:
        hash_values = self._get_hash_values(item)
        if self.redis:
            pipe = self.redis.pipeline()
            for h in hash_values:
                pipe.getbit(self.key_prefix, h)
            results = await pipe.execute()
            exists = all(results)
            logger.info(f"[BloomFilter] Check item: {item}, exists: {exists}")
            return exists
        else:
            return False


class MemoryBloomFilter:
    def __init__(self, expected_items: int = 1000000, false_positive_rate: float = 0.001):
        self.m = self._calculate_size(expected_items, false_positive_rate)
        self.k = self._calculate_hashes(expected_items, self.m)
        self.bit_array = bytearray((self.m + 7) // 8)

    def _calculate_size(self, n: int, p: float) -> int:
        return int(-(n * math.log(p)) / (math.log(2) ** 2))

    def _calculate_hashes(self, n: int, m: int) -> int:
        return int((m / n) * math.log(2))

    def _get_hash_values(self, item: str) -> list[int]:
        hash_values = []
        for i in range(self.k):
            h = hashlib.sha256(f"{item}{i}".encode()).hexdigest()
            hash_values.append(int(h, 16) % self.m)
        return hash_values

    async def add(self, item: str) -> None:
        hash_values = self._get_hash_values(item)
        for h in hash_values:
            byte_index = h // 8
            bit_index = h % 8
            self.bit_array[byte_index] |= (1 << bit_index)
        logger.info(f"[MemoryBloomFilter] Added item: {item}")

    async def contains(self, item: str) -> bool:
        hash_values = self._get_hash_values(item)
        for h in hash_values:
            byte_index = h // 8
            bit_index = h % 8
            if not (self.bit_array[byte_index] & (1 << bit_index)):
                logger.info(f"[MemoryBloomFilter] Item {item} not found")
                return False
        logger.info(f"[MemoryBloomFilter] Item {item} may exist")
        return True
