from flask import Flask, request, jsonify
import redis
import requests
from bs4 import BeautifulSoup
from elasticsearch import Elasticsearch
import threading
import csv
import os

app = Flask(__name__)
redis_client = redis.StrictRedis(host='localhost', port=6379, db=0)

class SeedUrlManager:
    def __init__(self):
        self.seed_urls = []

    def add_seed_url(self, url):
        self.seed_urls.append(url)

    def get_seed_urls(self):
        return self.seed_urls

class UrlDispatcher:
    def __init__(self):
        self.redis_client = redis.StrictRedis(host='localhost', port=6379, db=0)

    def dispatch_url(self, url, spider_id):
        self.redis_client.rpush(f'spider:{spider_id}:urls', url)

    def get_url(self, spider_id):
        return self.redis_client.lpop(f'spider:{spider_id}:urls')

# 初始化 Elasticsearch 客户端
es = Elasticsearch(hosts=["http://localhost:9200"])

# 初始化模块
seed_url_manager = SeedUrlManager()
url_dispatcher = UrlDispatcher()

# 添加种子 URL
seed_url_manager.add_seed_url('https://www.douban.com/search?q=字节跳动')
seed_url_manager.add_seed_url('https://www.douban.com/search?q=ByteDance')

# 根路由
@app.route('/')
def home():
    return "Welcome to the URL Dispatcher! Use the /dispatch endpoint to dispatch URLs."

# URL 分发接口
@app.route('/dispatch', methods=['POST'])
def dispatch_url():
    url = request.json.get('url')
    spider_id = request.json.get('spider_id')
    if url and spider_id:
        url_dispatcher.dispatch_url(url, spider_id)
        return jsonify({"status": "success", "message": f"URL {url} dispatched to spider {spider_id}"})
    return jsonify({"status": "error", "message": "Invalid request"})

@app.route('/api', methods=['POST'])
def api():
    data = request.get_json(silent=True)  # 静默解析，避免自动报错
    if not data:
        return {"error": "Invalid JSON"}, 400
    return {"success": True}

# 启动主节点
if __name__ == "__main__":
    # 将种子 URL 分发到爬虫节点
    for url in seed_url_manager.get_seed_urls():
        url_dispatcher.dispatch_url(url, spider_id=1)
    app.run(host='0.0.0.0', port=5000)

# 爬虫节点
redis_client = redis.StrictRedis(host='localhost', port=6379, db=0)
es = Elasticsearch()

class DataFetcher:
    def fetch(self, url):
        try:
            response = requests.get(url, timeout=10)
            if response.status_code == 200:
                return response.text
            else:
                return None
        except requests.RequestException as e:
            print(f"Error fetching {url}: {e}")
            return None

class DataParser:
    def parse(self, html):
        soup = BeautifulSoup(html, 'html.parser')
        title = soup.title.string if soup.title else "No Title"
        content = soup.get_text()

        # 提取包含“字节跳动”或“ByteDance”的句子
        keywords = self.extract_keywords(content)
        return {'title': title, 'content': content, 'keywords': keywords}

    def extract_keywords(self, text):
        # 定义关键字列表
        target_keywords = ["字节跳动", "ByteDance"]
        
        # 提取包含关键字的句子
        sentences = text.split("。")  # 按句号分割文本
        keywords = [sentence.strip() for sentence in sentences if any(kw in sentence for kw in target_keywords)]
        
        return keywords

class DataStorage:
    def __init__(self):
        self.csv_file = 'bytedance_keywords.csv'
        # 检查文件是否存在，如果不存在则创建并写入表头
        if not os.path.exists(self.csv_file):
            with open(self.csv_file, mode='w', newline='', encoding='utf-8') as file:
                writer = csv.writer(file)
                writer.writerow(['Title', 'Content', 'Keywords'])

    def store(self, data):
        # 存储到 Elasticsearch
        es.index(index='bytedance', body=data)
        
        # 存储到 CSV 文件
        with open(self.csv_file, mode='a', newline='', encoding='utf-8') as file:
            writer = csv.writer(file)
            writer.writerow([data['title'], data['content'], ", ".join(data['keywords'])])

class SpiderNode(threading.Thread):
    def __init__(self, spider_id):
        super().__init__()
        self.spider_id = spider_id
        self.data_fetcher = DataFetcher()
        self.data_parser = DataParser()
        self.data_storage = DataStorage()

    def run(self):
        while True:
            url = redis_client.lpop(f'spider:{self.spider_id}:urls')
            if url:
                url = url.decode('utf-8')
                print(f"Spider {self.spider_id} fetching URL: {url}")
                html = self.data_fetcher.fetch(url)
                if html:
                    data = self.data_parser.parse(html)
                    self.data_storage.store(data)
                    print(f"Spider {self.spider_id} stored data from URL: {url}")
            else:
                break

# 启动爬虫节点
if __name__ == "__main__":
    spider_node = SpiderNode(spider_id=1)
    spider_node.start()