"""
导出 GitHub Stars 到 CSV 文件
"""

import os
import sys
import csv

# 确保可以 import src 模块
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.config import load_config
from src.github_client import GitHubClient

config = load_config()
OUTPUT_FILE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'github_stars.csv')

print("=" * 60)
print("导出 GitHub Stars 到 CSV")
print("=" * 60)

# 1. 获取 GitHub Stars
print("\n[步骤 1] 获取 GitHub Stars...")
github = GitHubClient(config)
starred_repos = github.fetch_starred_repos()

print(f"获取到 {len(starred_repos)} 个 Star 项目")

# 2. 提取仓库信息
print("\n[步骤 2] 提取仓库信息...")
repos_info = [github.extract_repo_info(repo) for repo in starred_repos]

# 3. 按语言分类排序
print("\n[步骤 3] 按语言分类...")
repos_info.sort(key=lambda x: (x['language'], x['name']))

# 4. 导出到 CSV
print(f"\n[步骤 4] 导出到 CSV 文件...")

with open(OUTPUT_FILE, 'w', newline='', encoding='utf-8-sig') as csvfile:
    fieldnames = ['Name', '我的描述', 'Description', 'Language', 'Topics', 'Stars', 'URL', 'ID']
    writer = csv.DictWriter(csvfile, fieldnames=fieldnames)

    writer.writeheader()

    for repo in repos_info:
        writer.writerow({
            'Name': repo['name'],
            '我的描述': '',  # 空列，供用户填写
            'Description': repo['description'],
            'Language': repo['language'],
            'Topics': ', '.join(repo['topics']),
            'Stars': repo['stars'],
            'URL': repo['url'],
            'ID': repo['id']
        })

print(f"✅ 成功导出到 {OUTPUT_FILE}")
print(f"   共 {len(repos_info)} 个项目")
print(f"   文件大小: {os.path.getsize(OUTPUT_FILE) / 1024:.2f} KB")

print("\n" + "=" * 60)
print("下一步：将 CSV 导入到思源笔记")
print("=" * 60)
