#!/usr/bin/env python3

import shutil
import time
from pathlib import Path

from config_cnki import cfg
from cnki_pipeline import (
    download_pdfs_from_csv,
    ensure_dirs,
    get_home_url,
    print_environment_info,
    prompt_user,
    safe_get,
    start_driver,
)


def count_existing_pdfs(pdf_dir: Path) -> tuple[int, int]:
    if not pdf_dir.exists():
        return 0, 0
    complete = len(list(pdf_dir.glob("*.pdf")))
    incomplete = sum(
        len(list(pdf_dir.glob(pattern)))
        for pattern in ("*.crdownload", "*.part", "*.tmp")
    )
    return complete, incomplete


def main() -> None:
    ensure_dirs()
    if not cfg.META_CSV.exists():
        raise SystemExit(
            f"找不到 metadata CSV: {cfg.META_CSV}\n"
            "请先运行 cnki_pipeline.py 完成一次检索，再使用断点续下脚本。"
        )

    print_environment_info()
    complete, incomplete = count_existing_pdfs(cfg.PDF_DIR)

    print("\n" + "=" * 80)
    print("CNKI 断点续下 PDF 模式")
    print("=" * 80)
    print("不会重新搜索 CNKI。")
    print("直接读取:", cfg.META_CSV)
    print("PDF 输出目录:", cfg.PDF_DIR)
    print(f"当前已有完整 PDF: {complete} 个")
    print(f"当前残留临时下载文件: {incomplete} 个")
    print("已有完整 PDF 会自动跳过；未完成的文件会从对应论文重新下载。")
    print("=" * 80)

    driver = None
    temp_profile_dir = None
    try:
        driver, temp_profile_dir = start_driver()
        safe_get(driver, get_home_url(), label="CNKI 入口页")
        time.sleep(2)
        prompt_user(
            "请在当前 Chrome 中完成 CNKI 登录。\n"
            "登录后无需搜索，回到终端按回车，脚本会直接读取 CSV 续下 PDF。"
        )
        download_pdfs_from_csv(driver, cfg.META_CSV)
    finally:
        if driver is not None:
            try:
                driver.quit()
            except Exception:
                pass
        if temp_profile_dir is not None and temp_profile_dir.exists():
            shutil.rmtree(temp_profile_dir, ignore_errors=True)


if __name__ == "__main__":
    main()
