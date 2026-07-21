import time
from typing import Optional
from app.core.config import settings

class Snowflake:
    def __init__(self, worker_id: int = settings.SNOWFLAKE_WORKER_ID, datacenter_id: int = settings.SNOWFLAKE_DATACENTER_ID):
        if worker_id < 0 or worker_id > 31:
            raise ValueError("worker_id must be between 0 and 31")
        if datacenter_id < 0 or datacenter_id > 31:
            raise ValueError("datacenter_id must be between 0 and 31")
        
        self.worker_id = worker_id
        self.datacenter_id = datacenter_id
        self.sequence = 0
        self.last_timestamp = -1
        
        self.WORKER_ID_BITS = 5
        self.DATACENTER_ID_BITS = 5
        self.SEQUENCE_BITS = 12
        
        self.MAX_WORKER_ID = -1 ^ (-1 << self.WORKER_ID_BITS)
        self.MAX_DATACENTER_ID = -1 ^ (-1 << self.DATACENTER_ID_BITS)
        self.MAX_SEQUENCE = -1 ^ (-1 << self.SEQUENCE_BITS)
        
        self.WORKER_ID_SHIFT = self.SEQUENCE_BITS
        self.DATACENTER_ID_SHIFT = self.SEQUENCE_BITS + self.WORKER_ID_BITS
        self.TIMESTAMP_LEFT_SHIFT = self.SEQUENCE_BITS + self.WORKER_ID_BITS + self.DATACENTER_ID_BITS
        
        self.EPOCH = 1609459200000

    def _get_timestamp(self) -> int:
        return int(time.time() * 1000)

    def _wait_next_millis(self, last_timestamp: int) -> int:
        timestamp = self._get_timestamp()
        while timestamp <= last_timestamp:
            timestamp = self._get_timestamp()
        return timestamp

    def generate(self) -> int:
        timestamp = self._get_timestamp()
        
        if timestamp < self.last_timestamp:
            if self.last_timestamp - timestamp < 5:
                timestamp = self._wait_next_millis(self.last_timestamp)
            else:
                raise Exception(f"Clock moved backwards. Refusing to generate id for {self.last_timestamp - timestamp} milliseconds")
        
        if timestamp == self.last_timestamp:
            self.sequence = (self.sequence + 1) & self.MAX_SEQUENCE
            if self.sequence == 0:
                timestamp = self._wait_next_millis(self.last_timestamp)
        else:
            self.sequence = 0
        
        self.last_timestamp = timestamp
        
        return ((timestamp - self.EPOCH) << self.TIMESTAMP_LEFT_SHIFT) | \
               (self.datacenter_id << self.DATACENTER_ID_SHIFT) | \
               (self.worker_id << self.WORKER_ID_SHIFT) | \
               self.sequence


class Base62Encoder:
    ALPHABET = settings.SHORT_CODE_ALPHABET
    BASE = len(ALPHABET)

    @classmethod
    def encode(cls, number: int, length: int = settings.SHORT_CODE_LENGTH) -> str:
        if number == 0:
            return cls.ALPHABET[0] * length
        
        result = []
        while number > 0:
            number, remainder = divmod(number, cls.BASE)
            result.append(cls.ALPHABET[remainder])
        
        result = ''.join(reversed(result))
        padding_length = length - len(result)
        if padding_length > 0:
            result = cls.ALPHABET[0] * padding_length + result
        
        return result

    @classmethod
    def decode(cls, code: str) -> int:
        result = 0
        for char in code:
            result = result * cls.BASE + cls.ALPHABET.index(char)
        return result


snowflake = Snowflake()
base62_encoder = Base62Encoder()