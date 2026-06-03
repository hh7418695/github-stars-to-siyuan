"""
配置管理：加载、校验、提供所有运行时配置
"""

import os
import sys
from pathlib import Path
from dataclasses import dataclass, field
from typing import Optional

from dotenv import load_dotenv

# 项目根目录
PROJECT_ROOT = Path(__file__).resolve().parent.parent

# 运行时数据文件
SYNCED_REPOS_FILE = PROJECT_ROOT / "synced_repos.json"
EVALUATIONS_FILE = PROJECT_ROOT / "evaluations.json"


@dataclass
class Config:
    """应用配置"""

    # GitHub
    github_token: str

    # 思源笔记
    siyuan_auth_token: str
    siyuan_doc_id: str
    siyuan_api_url: str = "http://127.0.0.1:6806"

    # LLM 评价（可选）
    llm_api_key: Optional[str] = None
    llm_api_url: Optional[str] = None
    llm_model: str = "gpt-4o-mini"

    # 同步参数
    github_per_page: int = 100
    max_retries: int = 3
    request_timeout: int = 15
    readme_max_chars: int = 800

    # 思源表格列名
    col_name: str = "Name"
    col_my_note: str = "我的描述"
    col_desc: str = "Description"
    col_lang: str = "Language"
    col_topics: str = "Topics"
    col_stars: str = "Stars"
    col_id: str = "ID"

    @property
    def github_headers(self) -> dict:
        return {
            "Authorization": f"token {self.github_token}",
            "Accept": "application/vnd.github.v3+json",
            "User-Agent": "github-stars-sync/2.0",
        }

    @property
    def siyuan_headers(self) -> dict:
        return {
            "Authorization": f"Token {self.siyuan_auth_token}",
            "Content-Type": "application/json",
        }


def load_config() -> Config:
    """加载并校验配置，失败时打印明确错误并退出"""

    # 尝试从项目根目录加载 .env
    env_path = PROJECT_ROOT / ".env"
    if env_path.exists():
        load_dotenv(env_path)
    else:
        load_dotenv()

    errors = []

    github_token = os.getenv("GITHUB_TOKEN", "").strip()
    siyuan_token = os.getenv("SIYUAN_AUTH_TOKEN", "").strip()
    siyuan_doc_id = os.getenv("SIYUAN_DOC_ID", "").strip()
    siyuan_url = os.getenv("SIYUAN_API_URL", "http://127.0.0.1:6806").strip()

    if not github_token:
        errors.append("GITHUB_TOKEN 未配置 — 请在 .env 中设置 GitHub Personal Access Token")
    if not siyuan_token:
        errors.append("SIYUAN_AUTH_TOKEN 未配置 — 请在 .env 中设置思源笔记 API Token")
    if not siyuan_doc_id:
        errors.append("SIYUAN_DOC_ID 未配置 — 请在 .env 中设置思源笔记文档块 ID")

    if errors:
        print("❌ 配置错误：")
        for e in errors:
            print(f"   • {e}")
        print("\n请参考 .env.example 填写 .env 文件。")
        sys.exit(1)

    # LLM 配置（可选）
    llm_key = os.getenv("LLM_API_KEY", "").strip() or None
    llm_url = os.getenv("LLM_API_URL", "").strip() or None
    llm_model = os.getenv("LLM_MODEL", "gpt-4o-mini").strip()

    return Config(
        github_token=github_token,
        siyuan_auth_token=siyuan_token,
        siyuan_doc_id=siyuan_doc_id,
        siyuan_api_url=siyuan_url,
        llm_api_key=llm_key,
        llm_api_url=llm_url,
        llm_model=llm_model,
    )
