import gzip
from io import BytesIO


def decompress_gzip(data: bytes) -> bytes:
    """解压 Gzip 数据"""
    return gzip.decompress(data)


def compress_gzip(data: bytes) -> bytes:
    """压缩数据为 Gzip"""
    return gzip.compress(data)


def is_gzip_data(data: bytes) -> bool:
    """检测是否为 Gzip 数据"""
    return len(data) >= 2 and data[:2] == b'\x1f\x8b'
