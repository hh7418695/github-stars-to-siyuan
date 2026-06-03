"""
GitHub API 客户端：分页拉取 Star 列表 + 速率限制 + 重试 + README 获取
"""

import time
import logging
from typing import List, Dict, Optional

import requests

from .config import Config

logger = logging.getLogger(__name__)


class RateLimitError(Exception):
    """GitHub API 速率限制已耗尽"""


class GitHubClient:
    """GitHub REST API v3 客户端"""

    def __init__(self, config: Config):
        self.config = config
        self.session = requests.Session()
        self.session.headers.update(config.github_headers)

    # ── 重试骨架 ───────────────────────────────────────

    def _request(
        self,
        url: str,
        params: Optional[Dict] = None,
    ) -> requests.Response:
        """带速率限制检测 + 指数退避重试的 GET 请求"""
        last_error: Optional[Exception] = None

        for attempt in range(1, self.config.max_retries + 1):
            try:
                resp = self.session.get(
                    url,
                    params=params,
                    timeout=self.config.request_timeout,
                )

                # 速率限制检测
                if resp.status_code == 403:
                    remaining = resp.headers.get("X-RateLimit-Remaining")
                    if remaining == "0":
                        reset_ts = int(resp.headers.get("X-RateLimit-Reset", 0))
                        wait = max(reset_ts - int(time.time()), 0) + 1
                        logger.warning(
                            "GitHub API 速率限制已耗尽，等待 %d 秒 (重置于 %s)",
                            wait,
                            time.strftime("%H:%M:%S", time.localtime(reset_ts)),
                        )
                        if wait > 600:
                            raise RateLimitError(
                                f"速率限制等待时间过长 ({wait}s)，建议稍后重试"
                            )
                        time.sleep(wait)
                        continue

                # 服务端错误重试
                if resp.status_code >= 500:
                    raise requests.RequestException(
                        f"服务器错误 {resp.status_code}"
                    )

                resp.raise_for_status()
                return resp

            except (requests.ConnectionError, requests.Timeout) as e:
                last_error = e
                if attempt < self.config.max_retries:
                    delay = 2 ** attempt
                    logger.warning(
                        "GitHub API 请求失败 (尝试 %d/%d): %s，%ds 后重试",
                        attempt,
                        self.config.max_retries,
                        e,
                        delay,
                    )
                    time.sleep(delay)
                else:
                    raise

            except requests.RequestException as e:
                last_error = e
                if (
                    attempt < self.config.max_retries
                    and getattr(e, "response", None) is not None
                    and e.response.status_code >= 500
                ):
                    delay = 2 ** attempt
                    logger.warning(
                        "GitHub API 服务端错误 (尝试 %d/%d)，%ds 后重试",
                        attempt,
                        self.config.max_retries,
                        delay,
                    )
                    time.sleep(delay)
                else:
                    raise

        raise last_error  # type: ignore[misc]

    # ── Star 列表 ───────────────────────────────────────

    def fetch_starred_repos(self) -> List[Dict]:
        """获取用户所有 Star 项目，支持分页

        Returns:
            仓库原始 JSON 列表
        """
        starred: List[Dict] = []
        page = 1

        logger.info("正在从 GitHub 获取 Star 列表...")

        while True:
            resp = self._request(
                "https://api.github.com/user/starred",
                params={
                    "page": page,
                    "per_page": self.config.github_per_page,
                },
            )
            repos = resp.json()

            if not repos:
                break

            starred.extend(repos)
            logger.debug("第 %d 页: %d 个项目", page, len(repos))

            if len(repos) < self.config.github_per_page:
                break

            page += 1

        logger.info("共获取 %d 个 Star 项目 (%d 页)", len(starred), page)
        return starred

    # ── 信息提取 ────────────────────────────────────────

    @staticmethod
    def extract_repo_info(repo: Dict) -> Dict:
        """从 GitHub API 原始数据提取关键字段"""
        return {
            "id": str(repo["id"]),
            "name": repo["full_name"],
            "url": repo["html_url"],
            "description": (repo.get("description") or "").strip(),
            "language": repo.get("language") or "Unknown",
            "topics": repo.get("topics", []),
            "stars": repo["stargazers_count"],
        }

    # ── README 获取（供 AI 评价用）──────────────────────

    def fetch_readme_text(self, full_name: str) -> Optional[str]:
        """获取仓库 README 的纯文本内容（截取前 N 字符）

        Returns:
            README 文本，失败返回 None
        """
        try:
            # 先尝试获取 README 元信息
            resp = self._request(
                f"https://api.github.com/repos/{full_name}/readme"
            )
            data = resp.json()
            download_url = data.get("download_url")
            if not download_url:
                return None

            # 下载原始内容
            content_resp = self.session.get(
                download_url, timeout=self.config.request_timeout
            )
            content_resp.raise_for_status()
            text = content_resp.text

            # 截取前 N 字符
            max_chars = self.config.readme_max_chars
            if len(text) > max_chars:
                text = text[:max_chars] + "…"
            return text

        except Exception:
            logger.debug("无法获取 %s 的 README", full_name)
            return None
