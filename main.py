#!/usr/bin/env python3
"""
GitHub Stars → 思源笔记 同步工具 v2
"""
import sys, logging, argparse
from src.config import load_config
from src.syncer import run_sync

def setup_logging(verbose):
    level = logging.DEBUG if verbose else logging.INFO
    fmt = '%(asctime)s  %(levelname)-7s  %(message)s' if verbose else '%(message)s'
    datefmt = '%H:%M:%S' if verbose else None
    logging.basicConfig(level=level, format=fmt, datefmt=datefmt, stream=sys.stdout)

def main():
    p = argparse.ArgumentParser(description='GitHub Stars → 思源笔记 同步工具')
    p.add_argument('--dry-run', action='store_true', help='仅预览不写入')
    p.add_argument('--force-full', action='store_true', help='全量重新同步')
    p.add_argument('--no-eval', action='store_true', help='跳过 AI 评价')
    p.add_argument('--verbose', '-v', action='store_true', help='详细日志')
    args = p.parse_args()
    setup_logging(args.verbose)
    config = load_config()
    result = run_sync(config, dry_run=args.dry_run, force_full=args.force_full, no_eval=args.no_eval)
    if not result['success']:
        sys.exit(1)

if __name__ == '__main__':
    main()
