#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import os
import re
import shlex
import shutil
import subprocess
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent
META_CSV = PROJECT_ROOT / "Paper_test" / "cnki_metadata.csv"
PDF_DIR = PROJECT_ROOT / "Paper_test" / "pdfs"
MINERU_OUT = PROJECT_ROOT / "Paper_test" / "mineru_out"
RAW_DIR = PROJECT_ROOT / "raw"
TOTAL_MD = RAW_DIR / "total.md"
CONDA_SH = Path(os.getenv("CONDA_SH", "/opt/anaconda3/etc/profile.d/conda.sh"))
CONDA_ENV_NAME = os.getenv("CNKI_CONDA_ENV", "").strip()
BOOTSTRAP_ENV_VAR = "RUN_ALL_CONDA_BOOTSTRAPPED"


def bootstrap_conda_if_needed() -> None:
    if not CONDA_ENV_NAME:
        os.chdir(PROJECT_ROOT)
        return
    if os.environ.get(BOOTSTRAP_ENV_VAR) == "1":
        os.chdir(PROJECT_ROOT)
        return
    if os.environ.get("CONDA_DEFAULT_ENV") == CONDA_ENV_NAME:
        os.chdir(PROJECT_ROOT)
        return
    if not CONDA_SH.exists():
        print(f"⚠️ 找不到 conda 初始化脚本，继续使用当前 Python: {CONDA_SH}")
        os.chdir(PROJECT_ROOT)
        return

    script = Path(__file__).resolve()
    args = " ".join(shlex.quote(arg) for arg in [str(script), *sys.argv[1:]])
    command = (
        f"cd {shlex.quote(str(PROJECT_ROOT))} && "
        f"source {shlex.quote(str(CONDA_SH))} && "
        "conda deactivate >/dev/null 2>&1 || true && "
        f"conda activate {shlex.quote(CONDA_ENV_NAME)} && "
        f"export {BOOTSTRAP_ENV_VAR}=1 && "
        f"python {args}"
    )

    print(f"正在自动切换到 conda 环境: {CONDA_ENV_NAME}", flush=True)
    result = subprocess.run(["bash", "-lc", command], check=False)
    raise SystemExit(result.returncode)


def banner(title: str) -> None:
    print("\n" + "=" * 80)
    print(title)
    print("=" * 80)


def clean_text(text: str | None) -> str:
    text = "" if text is None else str(text)
    text = text.replace("\xa0", " ")
    return re.sub(r"\s+", " ", text).strip()


def sanitize_filename(text: str, maxlen: int = 120) -> str:
    text = re.sub(r'[\\/:*?"<>|]+', "_", str(text))
    text = re.sub(r"\s+", " ", text).strip(" ._")
    return (text or "untitled")[:maxlen]


def read_csv_rows(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        return []
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return [dict(row) for row in csv.DictReader(handle)]


def complete_pdf_files() -> list[Path]:
    if not PDF_DIR.exists():
        return []
    return sorted(
        path
        for path in PDF_DIR.glob("*.pdf")
        if path.is_file() and path.stat().st_size > 0
    )


def partial_pdf_count() -> int:
    if not PDF_DIR.exists():
        return 0
    return sum(
        len(list(PDF_DIR.glob(pattern)))
        for pattern in ("*.part", "*.crdownload", "*.tmp")
    )


def cnki_pdf_for_row_exists(row: dict[str, str]) -> bool:
    pdf_file = clean_text(row.get("pdf_file"))
    if pdf_file:
        candidate = Path(pdf_file).expanduser()
        if candidate.is_file() and candidate.stat().st_size > 0:
            return True
        local_candidate = PDF_DIR / Path(pdf_file).name
        if local_candidate.is_file() and local_candidate.stat().st_size > 0:
            return True

    paper_id = clean_text(row.get("paper_id"))
    title = clean_text(row.get("title"))
    if paper_id and any(PDF_DIR.glob(f"{paper_id}_*.pdf")):
        return True

    if title:
        stem = sanitize_filename(f"{paper_id}_{title}" if paper_id else title)
        if (PDF_DIR / f"{stem}.pdf").is_file():
            return True
        if any(PDF_DIR.glob(f"{stem}_*.pdf")):
            return True

    return False


def markdown_files() -> list[Path]:
    if not MINERU_OUT.exists():
        return []
    return sorted(MINERU_OUT.rglob("txt/*.md"))


def raw_markdown_files() -> list[Path]:
    if not RAW_DIR.exists():
        return []
    return sorted(path for path in RAW_DIR.glob("*.md") if path.name != "total.md")


def clear_directory_contents(path: Path) -> int:
    path.mkdir(parents=True, exist_ok=True)
    removed = 0
    for child in path.iterdir():
        if child.is_dir() and not child.is_symlink():
            shutil.rmtree(child)
        else:
            child.unlink()
        removed += 1
    return removed


def cleanup_old_outputs() -> None:
    banner("清理旧输出")
    targets = [PDF_DIR, MINERU_OUT, RAW_DIR]
    for target in targets:
        removed = clear_directory_contents(target)
        print(f"已清理 {removed:>3} 项: {target}")


def maybe_cleanup_old_outputs(args: argparse.Namespace) -> None:
    if args.start_at != "download":
        return
    if args.no_clean:
        print("已按 --no-clean 跳过旧输出清理。")
        return
    if args.clean:
        cleanup_old_outputs()
        return

    banner("旧输出清理")
    print("完整新爬取前通常应该清理旧内容，避免旧 PDF / MinerU / raw 混入新主题。")
    print("将清理这些目录的内容，不删除目录本身：")
    print("-", PDF_DIR)
    print("-", MINERU_OUT)
    print("-", RAW_DIR)
    answer = input(">>> 输入 y 清理；直接回车跳过；输入 q 停止：").strip().lower()
    if answer == "q":
        raise SystemExit(0)
    if answer in {"y", "yes"}:
        cleanup_old_outputs()
    else:
        print("已跳过旧输出清理。")


def run_script(script_name: str) -> int:
    script_path = PROJECT_ROOT / script_name
    banner(f"执行步骤: {script_name}")
    if not script_path.exists():
        print(f"找不到脚本: {script_path}")
        return 2

    result = subprocess.run(
        [sys.executable, str(script_path)],
        cwd=PROJECT_ROOT,
        check=False,
    )
    return int(result.returncode)


def ask_after_problem(message: str, retry_label: str | None = None) -> str:
    print("\n" + "-" * 80)
    print(message)
    print("-" * 80)
    if retry_label:
        prompt = f">>> 按回车继续；输入 r {retry_label}；输入 q 停止："
    else:
        prompt = ">>> 按回车继续；输入 q 停止："

    while True:
        answer = input(prompt).strip().lower()
        if answer in {"", "r", "q"}:
            if answer == "r" and not retry_label:
                print("这个步骤没有重试动作，请按回车继续或输入 q 停止。")
                continue
            return answer
        print("只支持：回车 / r / q")


def handle_failed_script(script_name: str, retry_script: str | None = None) -> bool:
    message = f"{script_name} 返回失败。"
    while True:
        answer = ask_after_problem(
            message,
            retry_label=f"重新执行 {retry_script or script_name}" if retry_script or script_name else None,
        )
        if answer == "q":
            return False
        if answer == "":
            return True
        code = run_script(retry_script or script_name)
        if code == 0:
            return True
        message = f"{retry_script or script_name} 仍然失败。"


def download_report() -> tuple[int, int, list[dict[str, str]]]:
    rows = read_csv_rows(META_CSV)
    expected = len(rows)
    pdfs = complete_pdf_files()

    if expected == 0:
        return 0, len(pdfs), []

    matched_rows = [row for row in rows if cnki_pdf_for_row_exists(row)]
    numeric_pdfs = [path for path in pdfs if path.stem.isdigit()]

    if matched_rows:
        missing = [row for row in rows if not cnki_pdf_for_row_exists(row)]
        complete = expected - len(missing)
        return expected, complete, missing

    if len(numeric_pdfs) >= expected:
        return expected, expected, []

    complete = min(len(pdfs), expected)
    missing_count = max(0, expected - complete)
    return expected, complete, rows[-missing_count:] if missing_count else []


def print_missing_rows(missing: list[dict[str, str]], limit: int = 10) -> None:
    if not missing:
        return
    print(f"缺失/未匹配论文预览：前 {min(limit, len(missing))} / {len(missing)} 篇")
    for index, row in enumerate(missing[:limit], start=1):
        paper_id = clean_text(row.get("paper_id"))
        title = clean_text(row.get("title"))
        status = clean_text(row.get("download_status"))
        print(f"{index:>3}. {paper_id} | {status} | {title[:80]}")


def ensure_download_ready() -> bool:
    while True:
        expected, complete, missing = download_report()
        partial = partial_pdf_count()

        banner("下载结果检查")
        print("metadata:", META_CSV)
        print("PDF 目录:", PDF_DIR)
        print(f"计划下载: {expected} 篇")
        print(f"完整 PDF: {complete} 篇")
        print(f"残留临时文件: {partial} 个")

        if expected == 0:
            print("metadata 里没有选择论文。流程到这里结束，不进入 MinerU 转换。")
            return False

        if complete >= expected:
            print("下载检查通过。")
            return True

        print(f"还有 {expected - complete} 篇没有完整 PDF。")
        print_missing_rows(missing)
        answer = ask_after_problem(
            "下载没有全部完成。你可以重试断点续下，也可以接受当前 PDF 数量继续转换。",
            retry_label="运行 duandianxv.py 断点续下",
        )
        if answer == "q":
            return False
        if answer == "":
            return True
        code = run_script("duandianxv.py")
        if code != 0 and not handle_failed_script("duandianxv.py"):
            return False


def ensure_conversion_ready() -> bool:
    expected = len(complete_pdf_files())
    converted = len(markdown_files())

    banner("MinerU 转换结果检查")
    print("PDF 数量:", expected)
    print("Markdown 数量:", converted)
    print("MinerU 输出目录:", MINERU_OUT)

    if expected == 0:
        print("没有 PDF，不能转换。")
        return False

    if converted >= expected:
        print("转换检查通过。")
        return True

    answer = ask_after_problem(
        f"转换数量不足：PDF {expected} 个，Markdown {converted} 个。",
        retry_label="重新执行 mineru_convert.py",
    )
    if answer == "q":
        return False
    if answer == "":
        return converted > 0

    code = run_script("mineru_convert.py")
    if code != 0 and not handle_failed_script("mineru_convert.py"):
        return False
    return ensure_conversion_ready()


def ensure_merge_ready() -> bool:
    converted = len(markdown_files())
    raw_files = raw_markdown_files()

    banner("Markdown 合并结果检查")
    print("MinerU Markdown:", converted)
    print("raw Markdown:", len(raw_files))
    print("total.md:", TOTAL_MD)

    if converted == 0:
        print("没有 MinerU Markdown，不能合并。")
        return False

    if len(raw_files) == converted and TOTAL_MD.exists() and TOTAL_MD.stat().st_size > 0:
        print("合并检查通过。")
        return True

    answer = ask_after_problem(
        "合并结果数量不一致，或 total.md 不存在。",
        retry_label="重新执行 totalmd.py",
    )
    if answer == "q":
        return False
    if answer == "":
        return TOTAL_MD.exists()

    code = run_script("totalmd.py")
    if code != 0 and not handle_failed_script("totalmd.py"):
        return False
    return ensure_merge_ready()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="CNKI 文献下载 -> MinerU 转换 -> Markdown 合并总流程。")
    parser.add_argument(
        "--start-at",
        choices=("download", "convert", "merge"),
        default="download",
        help="从哪个步骤开始。默认 download。",
    )
    clean_group = parser.add_mutually_exclusive_group()
    clean_group.add_argument(
        "--clean",
        action="store_true",
        help="完整下载流程开始前，自动清空 Paper_test/pdfs、Paper_test/mineru_out 和 raw。",
    )
    clean_group.add_argument(
        "--no-clean",
        action="store_true",
        help="完整下载流程开始前，不询问也不清理旧输出。",
    )
    return parser.parse_args()


def main() -> None:
    bootstrap_conda_if_needed()
    args = parse_args()

    banner("CNKI 总流程")
    print("目录:", PROJECT_ROOT)
    print("Python:", sys.executable)
    print("Conda 环境:", os.environ.get("CONDA_DEFAULT_ENV", "(未检测到)"))
    print("流程: 下载/断点检查 -> MinerU 转换 -> totalmd 合并")
    print("原来的分开执行脚本仍然可以单独使用。")

    if args.start_at == "download":
        maybe_cleanup_old_outputs(args)
        code = run_script("cnki_pipeline.py")
        if code != 0 and not handle_failed_script("cnki_pipeline.py"):
            raise SystemExit(1)

    if args.start_at in {"download", "convert"}:
        if not ensure_download_ready():
            raise SystemExit(0)
        code = run_script("mineru_convert.py")
        if code != 0 and not handle_failed_script("mineru_convert.py"):
            raise SystemExit(1)

    if args.start_at in {"download", "convert", "merge"}:
        if not ensure_conversion_ready():
            raise SystemExit(0)
        code = run_script("totalmd.py")
        if code != 0 and not handle_failed_script("totalmd.py"):
            raise SystemExit(1)
        if not ensure_merge_ready():
            raise SystemExit(1)

    banner("CNKI 总流程完成")
    print("raw 目录:", RAW_DIR)
    print("合并文件:", TOTAL_MD)


if __name__ == "__main__":
    main()
