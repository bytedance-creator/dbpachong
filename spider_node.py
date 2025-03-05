import redis
from bs4 import BeautifulSoup
import requests
from elasticsearch import Elasticsearch
import threading

# 初始化 Redis 客户端
redis_client = redis.StrictRedis(host='localhost', port=6379, db=0)

# 初始化 Elasticsearch 客户端
es = Elasticsearch(hosts=["http://localhost:9200"])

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
        return {'title': title, 'content': content}

class DataStorage:
    def store(self, data):
        es.index(index='douban', body=data)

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