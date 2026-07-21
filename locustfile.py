from locust import HttpUser, task, between, constant_throughput
import random
import string
from datetime import datetime, timedelta

BASE_URL = "http://localhost:8000"

def generate_random_string(length: int = 10) -> str:
    """生成随机字符串"""
    return ''.join(random.choices(string.ascii_lowercase + string.digits, k=length))

def generate_random_email() -> str:
    """生成随机邮箱"""
    return f"test_{generate_random_string()}@example.com"

def generate_random_long_url() -> str:
    """生成随机长链接"""
    domains = ["example.com", "google.com", "github.com", "baidu.com", "taobao.com"]
    paths = ["article", "product", "page", "blog", "search"]
    return f"https://{random.choice(domains)}/{random.choice(paths)}/{generate_random_string(20)}"

class ShortLinkUser(HttpUser):
    """短链接服务性能测试用户"""
    wait_time = between(0.1, 0.5)
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.token = None
        self.username = None
        self.short_code = None
    
    @task(1)
    def user_register(self):
        """用户注册"""
        self.username = f"user_{generate_random_string()}"
        payload = {
            "username": self.username,
            "email": generate_random_email(),
            "password": "Password123"
        }
        with self.client.post("/api/register", json=payload, catch_response=True) as response:
            if response.status_code == 200:
                response.success()
            elif response.status_code == 400:
                response.success()
            else:
                response.failure(f"Register failed with status {response.status_code}")
    
    @task(2)
    def user_login(self):
        """用户登录"""
        if not self.username:
            self.username = f"user_{generate_random_string()}"
            self.register_and_login()
            return
        
        payload = {
            "username": self.username,
            "password": "Password123"
        }
        with self.client.post("/api/login", data=payload, catch_response=True) as response:
            if response.status_code == 200:
                self.token = response.json().get("access_token")
                response.success()
            else:
                self.register_and_login()
                response.success()
    
    def register_and_login(self):
        """注册并登录"""
        self.username = f"user_{generate_random_string()}"
        register_payload = {
            "username": self.username,
            "email": generate_random_email(),
            "password": "Password123"
        }
        self.client.post("/api/register", json=register_payload)
        
        login_payload = {
            "username": self.username,
            "password": "Password123"
        }
        response = self.client.post("/api/login", data=login_payload)
        self.token = response.json().get("access_token")
    
    @task(3)
    def create_short_link(self):
        """创建短链接"""
        if not self.token:
            self.register_and_login()
        
        payload = {
            "long_url": generate_random_long_url()
        }
        headers = {"Authorization": f"Bearer {self.token}"}
        
        with self.client.post("/api/shorten", json=payload, headers=headers, catch_response=True) as response:
            if response.status_code == 200:
                data = response.json()
                self.short_code = data.get("short_code")
                response.success()
            elif response.status_code == 401:
                self.register_and_login()
                response.success()
            else:
                response.failure(f"Create short link failed with status {response.status_code}")
    
    @task(10)
    def redirect_short_link(self):
        """短链接重定向（最频繁的操作）"""
        if not self.short_code:
            self.create_short_link()
            if not self.short_code:
                return
        
        with self.client.get(f"/{self.short_code}", allow_redirects=False, catch_response=True) as response:
            if response.status_code == 302:
                response.success()
            elif response.status_code == 404:
                self.create_short_link()
                response.success()
            else:
                response.failure(f"Redirect failed with status {response.status_code}")
    
    @task(2)
    def get_link_stats(self):
        """获取短链接统计"""
        if not self.short_code:
            self.create_short_link()
            if not self.short_code:
                return
        
        with self.client.get(f"/api/stats/{self.short_code}", catch_response=True) as response:
            if response.status_code == 200:
                response.success()
            elif response.status_code == 404:
                self.create_short_link()
                response.success()
            else:
                response.failure(f"Get stats failed with status {response.status_code}")
    
    @task(1)
    def health_check(self):
        """健康检查"""
        with self.client.get("/health", catch_response=True) as response:
            if response.status_code == 200:
                response.success()
            else:
                response.failure(f"Health check failed with status {response.status_code}")

class HighThroughputUser(HttpUser):
    """高吞吐量测试用户（仅重定向）"""
    wait_time = constant_throughput(10)
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.short_codes = []
    
    def on_start(self):
        """初始化时创建一些短链接"""
        username = f"perf_{generate_random_string()}"
        payload = {
            "username": username,
            "email": generate_random_email(),
            "password": "Password123"
        }
        self.client.post("/api/register", json=payload)
        
        login_payload = {
            "username": username,
            "password": "Password123"
        }
        login_response = self.client.post("/api/login", data=login_payload)
        token = login_response.json().get("access_token")
        headers = {"Authorization": f"Bearer {token}"}
        
        for _ in range(10):
            create_payload = {"long_url": generate_random_long_url()}
            create_response = self.client.post("/api/shorten", json=create_payload, headers=headers)
            if create_response.status_code == 200:
                self.short_codes.append(create_response.json().get("short_code"))
    
    @task
    def redirect_short_link(self):
        """持续重定向测试"""
        if not self.short_codes:
            return
        
        short_code = random.choice(self.short_codes)
        with self.client.get(f"/{short_code}", allow_redirects=False, catch_response=True) as response:
            if response.status_code == 302:
                response.success()
            else:
                response.failure(f"Redirect failed with status {response.status_code}")
