"""API 测试脚本"""
import sys
import json

# 使用 httpx 或 urllib
try:
    import httpx
    HAS_HTTPX = True
except ImportError:
    HAS_HTTPX = False

BASE_URL = "http://localhost:8000"
HEADERS = {
    "Content-Type": "application/json",
    "X-API-Key": "your-secret-api-key-change-in-production"
}


def test_api():
    print("=== Lighthouse Collector API 测试 ===\n")

    if HAS_HTTPX:
        client = httpx.Client(base_url=BASE_URL, headers=HEADERS)

        # 测试根路径
        print("1. 测试根路径...")
        r = client.get("/")
        print(f"   状态码: {r.status_code}")
        print(f"   响应: {r.text}\n")

        # 测试健康检查
        print("2. 测试健康检查...")
        r = client.get("/health")
        print(f"   状态码: {r.status_code}")
        print(f"   响应: {r.text}\n")

        # 测试客户端注册
        print("3. 测试客户端注册...")
        r = client.post("/api/clients/register", json={
            "id": "test-client-1",
            "name": "Test Client",
            "region": "Singapore"
        })
        print(f"   状态码: {r.status_code}")
        print(f"   响应: {r.text}\n")

        # 测试获取客户端列表
        print("4. 测试获取客户端列表...")
        r = client.get("/api/clients/list")
        print(f"   状态码: {r.status_code}")
        print(f"   响应: {r.text}\n")

        # 测试创建任务
        print("5. 测试创建任务...")
        r = client.post("/api/tasks/create", json={
            "url": "https://example.com",
            "priority": 1
        })
        print(f"   状态码: {r.status_code}")
        print(f"   响应: {r.text}\n")

        # 测试获取任务列表
        print("6. 测试获取任务列表...")
        r = client.get("/api/tasks/list")
        print(f"   状态码: {r.status_code}")
        print(f"   响应: {r.text}\n")

        # 测试抢占任务
        print("7. 测试抢占任务...")
        r = client.post("/api/tasks/claim", json={
            "client_id": "test-client-1",
            "count": 1
        })
        print(f"   状态码: {r.status_code}")
        print(f"   响应: {r.text}\n")

        # 测试性能统计
        print("8. 测试性能统计...")
        r = client.get("/api/analytics/summary")
        print(f"   状态码: {r.status_code}")
        print(f"   响应: {r.text}\n")

        client.close()
        print("=== 测试完成 ===")
    else:
        print("httpx 未安装，请安装: pip install httpx")


if __name__ == "__main__":
    test_api()
