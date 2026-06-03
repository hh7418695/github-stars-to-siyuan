"""
同步编排器：状态管理 + 双重去重 + 分批整表同步 + 汇总报告
"""

import json
import logging
from typing import List, Dict, Set, Optional

from .config import Config, SYNCED_REPOS_FILE
from .github_client import GitHubClient
from .siyuan_client import SiYuanClient
from .evaluator import Evaluator

logger = logging.getLogger(__name__)

# 每张表格最多包含的仓库数（思源笔记大表格渲染限制）
BATCH_SIZE = 50


class SyncManager:
    """同步状态管理器：原子读写 synced_repos.json"""

    def __init__(self):
        self._synced_ids: Set[str] = set()
        self._load()

    def _load(self):
        """加载已同步仓库 ID"""
        if SYNCED_REPOS_FILE.exists():
            try:
                with open(SYNCED_REPOS_FILE, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    ids = data.get("synced_ids", [])
                    self._synced_ids = set(ids)
                logger.debug("已加载 %d 条同步记录", len(self._synced_ids))
            except Exception:
                logger.warning("同步记录文件损坏，将重新开始")
                self._synced_ids = set()

    def _save(self):
        """原子持久化：写临时文件 → rename"""
        tmp = SYNCED_REPOS_FILE.with_suffix(".tmp")
        try:
            payload = {
                "synced_ids": sorted(self._synced_ids),
                "count": len(self._synced_ids),
            }
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(payload, f, ensure_ascii=False, indent=2)
            tmp.replace(SYNCED_REPOS_FILE)
        except Exception as e:
            logger.error("保存同步记录失败: %s", e)

    def is_synced(self, repo_id: str) -> bool:
        return repo_id in self._synced_ids

    def mark_synced(self, repo_id: str):
        self._synced_ids.add(repo_id)
        self._save()

    def mark_batch_synced(self, repo_ids: List[str]):
        for rid in repo_ids:
            self._synced_ids.add(rid)
        self._save()

    @property
    def count(self) -> int:
        return len(self._synced_ids)


def run_sync(
    config: Config,
    dry_run: bool = False,
    force_full: bool = False,
    no_eval: bool = False,
) -> Dict:
    """执行完整的同步流程

    Args:
        config: 应用配置
        dry_run: 仅拉取不写入
        force_full: 忽略本地缓存，全量同步（并清空文档）
        no_eval: 跳过 AI 评价

    Returns:
        同步汇总 dict
    """
    github = GitHubClient(config)
    siyuan = SiYuanClient(config)
    state = SyncManager()

    # 如果强制全量，清空本地状态
    if force_full:
        logger.warning("已启用 --force-full，忽略本地同步记录")
        state._synced_ids.clear()
        state._save()

    # ── 阶段 1: 前置检查 ───────────────────────────────

    logger.info("=" * 50)
    logger.info("阶段 1/4: 前置检查")
    logger.info("=" * 50)

    if not siyuan.health_check():
        return {"success": False, "error": "思源笔记不可达"}

    if not siyuan.validate_document():
        return {"success": False, "error": "文档 ID 无效"}

    # ── 阶段 2: 拉取 GitHub Stars ──────────────────────

    logger.info("=" * 50)
    logger.info("阶段 2/4: 拉取 GitHub Stars")
    logger.info("=" * 50)

    try:
        raw_repos = github.fetch_starred_repos()
    except Exception as e:
        logger.error("获取 GitHub Stars 失败: %s", e)
        return {"success": False, "error": str(e)}

    if not raw_repos:
        logger.info("没有 Star 项目")
        return {"success": True, "total": 0, "new": 0, "synced": 0}

    all_repos = [github.extract_repo_info(r) for r in raw_repos]
    logger.info("共 %d 个 Star 项目", len(all_repos))

    # ── 阶段 3: 去重 ────────────────────────────────────

    logger.info("=" * 50)
    logger.info("阶段 3/4: 去重检测")
    logger.info("=" * 50)

    # 双重去重：本地缓存 + 思源已有内容
    siyuan_ids = siyuan.get_existing_repo_ids()
    local_ids = state._synced_ids
    known_ids = local_ids | siyuan_ids

    if siyuan_ids:
        logger.info(
            "去重依据: 本地 %d 条 + 思源文档 %d 条 = 合并 %d 条",
            len(local_ids), len(siyuan_ids), len(known_ids),
        )

    new_repos = [r for r in all_repos if r["id"] not in known_ids]
    logger.info("需要同步: %d 个新项目", len(new_repos))

    if not new_repos:
        logger.info("没有新项目需要同步，已是最新")
        return {
            "success": True,
            "total": len(all_repos),
            "new": 0,
            "synced": state.count,
        }

    # ── 阶段 4: 分批整表同步 ────────────────────────────

    logger.info("=" * 50)
    logger.info("阶段 4/4: 分批整表同步")
    logger.info("=" * 50)

    if dry_run:
        logger.info("🔍 DRY RUN 模式 — 不会实际写入思源笔记")
        logger.info("将同步以下 %d 个项目:", len(new_repos))
        for r in new_repos[:20]:
            logger.info("  • %s (%s) ⭐%d", r["name"], r["language"], r["stars"])
        if len(new_repos) > 20:
            logger.info("  … 等 %d 个", len(new_repos) - 20)
        return {
            "success": True,
            "total": len(all_repos),
            "new": len(new_repos),
            "synced": state.count,
            "dry_run": True,
        }

    # 强制全量时，先清空文档
    if force_full:
        logger.info("清空思源文档中的旧内容...")
        siyuan.clear_document()

    # 按语言排序，让同类项目集中
    new_repos.sort(key=lambda r: (r["language"], r["name"]))

    # 分批
    batches = [
        new_repos[i : i + BATCH_SIZE]
        for i in range(0, len(new_repos), BATCH_SIZE)
    ]
    total_batches = len(batches)
    logger.info("共 %d 个批次，每批最多 %d 个项目", total_batches, BATCH_SIZE)

    # 初始化评价器
    evaluator = Evaluator(config) if not no_eval else None
    if evaluator and evaluator.enabled:
        logger.info("AI 评价已启用")
    elif no_eval:
        logger.info("AI 评价已通过 --no-eval 禁用")
    else:
        logger.info("AI 评价未配置，跳过")

    success_count = 0
    fail_count = 0
    eval_count = 0

    for batch_idx, batch in enumerate(batches, 1):
        batch_start = (batch_idx - 1) * BATCH_SIZE + 1
        batch_end = batch_start + len(batch) - 1
        batch_label = f"第 {batch_start}-{batch_end} 个"

        logger.info(
            "批次 %d/%d: %d 个项目 (%s)",
            batch_idx, total_batches, len(batch), batch_label,
        )

        # AI 评价：逐个生成
        notes: Dict[str, str] = {}
        if evaluator and evaluator.enabled:
            for repo in batch:
                readme = github.fetch_readme_text(repo["name"])
                note = evaluator.evaluate(repo, readme)
                if note:
                    notes[repo["id"]] = note
                    eval_count += 1

        # 整表写入
        ok = siyuan.append_table(batch, notes, batch_label)
        if ok:
            state.mark_batch_synced([r["id"] for r in batch])
            success_count += len(batch)
            logger.info(
                "✅ 批次 %d/%d 写入成功 (%d 行)",
                batch_idx, total_batches, len(batch),
            )
        else:
            fail_count += len(batch)
            logger.error("❌ 批次 %d/%d 写入失败", batch_idx, total_batches)

    # ── 汇总 ────────────────────────────────────────────

    logger.info("=" * 50)
    logger.info("同步完成")
    logger.info("=" * 50)
    logger.info("  总 Star 数:   %d", len(all_repos))
    logger.info("  本次新增:     %d", success_count)
    logger.info("  写入失败:     %d", fail_count)
    logger.info("  表格数:       %d", total_batches)
    if eval_count:
        logger.info("  AI 评价:      %d 条", eval_count)
    logger.info("  累计已同步:   %d", state.count)

    return {
        "success": fail_count == 0,
        "total": len(all_repos),
        "new": success_count,
        "failed": fail_count,
        "batches": total_batches,
        "evaluated": eval_count,
        "synced": state.count,
    }
