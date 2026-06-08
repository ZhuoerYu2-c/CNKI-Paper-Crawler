from __future__ import annotations

import csv
import json
import os
import re
import shutil
import sys
import time
import zipfile
from pathlib import Path

import requests


PROJECT_ROOT = Path(__file__).resolve().parent
PDF_DIR = PROJECT_ROOT / "Paper_test" / "pdfs"
OUT_BASE = PROJECT_ROOT / "Paper_test" / "mineru_out"
RENAME_MAP_CSV = PROJECT_ROOT / "Paper_test" / "cnki_rename_map.csv"
METADATA_CSV = PROJECT_ROOT / "Paper_test" / "cnki_metadata.csv"

# None/None 表示自动转换 1-N；也可以手动填写，例如 START_N = 5, END_N = 20。
START_N: int | None = None
END_N: int | None = None

OUTPUT_FORMAT = "md"        # "md" 或 "latex"
MODEL_VERSION = "pipeline"  # "pipeline" 或 "vlm"
ENABLE_FORMULA = True
ENABLE_TABLE = True
LANGUAGE = "ch"
POLL_INTERVAL = 3
POLL_TIMEOUT_SEC = 1800
RENAME_PDFS_BEFORE_RUN = True


def print_environment_info() -> None:
    print("=" * 80)
    print("Python 可执行文件:", sys.executable)
    print("Python 版本:", sys.version.replace("\n", " "))
    print("当前工作目录:", os.getcwd())
    print("=" * 80)

    packages = [
        ("requests", "requests"),
    ]

    print(f"{'安装包名':<22}{'导入名':<22}{'版本':<18}{'状态'}")
    print("-" * 78)
    for pip_name, import_name in packages:
        try:
            module = __import__(import_name)
            version = getattr(module, "__version__", "UNKNOWN")
            status = "OK"
        except Exception as exc:
            version = "NOT INSTALLED"
            status = f"{type(exc).__name__}: {exc}"
        print(f"{pip_name:<22}{import_name:<22}{version:<18}{status}")


def die(message: str) -> None:
    raise RuntimeError(message)


def ensure_dirs() -> None:
    PDF_DIR.mkdir(parents=True, exist_ok=True)
    OUT_BASE.mkdir(parents=True, exist_ok=True)


def load_mineru_token() -> str:
    env_token = (os.getenv("MINERU_TOKEN") or "").strip()
    if env_token:
        return env_token

    candidate_scripts = [
        PROJECT_ROOT / "token.txt",
    ]

    for candidate in candidate_scripts:
        if not candidate.exists():
            continue

        if candidate.name == "token.txt":
            token = candidate.read_text(encoding="utf-8").strip()
            if token:
                return token
            continue

    die(
        "没有找到 MinerU token。请设置环境变量 MINERU_TOKEN，"
        "或者在当前目录放一个 token.txt。"
    )


TOKEN = load_mineru_token()
BASE = "https://mineru.net"
H_JSON = {
    "Content-Type": "application/json",
    "Authorization": f"Bearer {TOKEN}",
}


def sanitize_filename(text: str, maxlen: int = 120) -> str:
    text = re.sub(r'[\\/:*?"<>|]+', "_", str(text))
    text = re.sub(r"\s+", " ", text).strip(" ._")
    return (text or "untitled")[:maxlen]


def load_metadata_by_pdf_name() -> dict[str, dict[str, str]]:
    if not METADATA_CSV.exists():
        return {}

    result: dict[str, dict[str, str]] = {}
    with METADATA_CSV.open("r", encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            pdf_file = (row.get("pdf_file") or "").strip()
            if pdf_file:
                result[Path(pdf_file).name] = dict(row)
    return result


def write_rename_map(rows: list[dict[str, str]]) -> None:
    RENAME_MAP_CSV.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = ["index", "new_pdf", "original_pdf", "paper_id", "title"]
    with RENAME_MAP_CSV.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)
    print("[rename] 映射表:", RENAME_MAP_CSV)


def read_rename_map() -> list[dict[str, str]]:
    if not RENAME_MAP_CSV.exists():
        return []
    with RENAME_MAP_CSV.open("r", encoding="utf-8-sig", newline="") as handle:
        return [dict(row) for row in csv.DictReader(handle)]


def rename_pdfs_sequentially(pdf_dir: Path) -> list[tuple[int, Path]]:
    pdfs = sorted(p for p in pdf_dir.iterdir() if p.is_file() and p.suffix.lower() == ".pdf")
    if not pdfs:
        die(f"目录里没有 PDF 文件：{pdf_dir}")

    numeric_pdfs = sorted(
        (path for path in pdfs if path.stem.isdigit()),
        key=lambda path: int(path.stem),
    )
    named_pdfs = sorted(path for path in pdfs if not path.stem.isdigit())
    if not named_pdfs:
        print("[rename] PDF 已经是数字文件名，不重复重命名。")
        return build_pdf_inventory()

    print("\n" + "=" * 80)
    print("[rename] 开始顺序重命名 PDF ...")
    print("[rename] 目录：", pdf_dir)

    metadata_by_pdf = load_metadata_by_pdf_name()
    start_index = max((int(path.stem) for path in numeric_pdfs), default=0) + 1
    rename_rows = read_rename_map() if numeric_pdfs else []

    for index, path in enumerate(named_pdfs, start=start_index):
        original_name = path.name
        final_path = pdf_dir / f"{index}.pdf"
        if final_path.exists():
            die(f"目标数字 PDF 已存在，拒绝覆盖: {final_path}")
        path.rename(final_path)
        print(f"[rename] {original_name} -> {final_path.name}")
        metadata = metadata_by_pdf.get(original_name, {})
        rename_rows.append(
            {
                "index": str(index),
                "new_pdf": final_path.name,
                "original_pdf": original_name,
                "paper_id": (metadata.get("paper_id") or "").strip(),
                "title": (metadata.get("title") or "").strip(),
            }
        )

    write_rename_map(rename_rows)
    print("[rename] ✅ 重命名完成")
    return build_pdf_inventory()


def build_pdf_inventory() -> list[tuple[int, Path]]:
    pdfs = sorted(
        p for p in PDF_DIR.iterdir()
        if p.is_file() and p.suffix.lower() == ".pdf" and p.stem.isdigit()
    )
    if not pdfs:
        die(f"目录里没有可处理的 PDF：{PDF_DIR}")

    indexed_files: list[tuple[int, Path]] = []
    for path in pdfs:
        index = int(path.stem)
        size_mb = path.stat().st_size / (1024 * 1024)
        print(f"[check] {path.name} size={size_mb:.2f}MB")
        indexed_files.append((index, path))
    return indexed_files


def resolve_pdf_range(indexed_files: list[tuple[int, Path]]) -> list[tuple[int, Path]]:
    if not indexed_files:
        die(f"目录里没有可处理的 PDF：{PDF_DIR}")

    available = {index: path for index, path in indexed_files}
    start_n = int(START_N) if START_N is not None else min(available)
    end_n = int(END_N) if END_N is not None else max(available)

    if start_n < 1 or end_n < 1 or start_n > end_n:
        die(f"范围错误：START_N={start_n}, END_N={end_n}")

    missing = [index for index in range(start_n, end_n + 1) if index not in available]
    if missing:
        die(f"范围内缺少 PDF 编号：{missing}")

    print(f"[range] 实际转换范围：{start_n}-{end_n}")
    return [(index, available[index]) for index in range(start_n, end_n + 1)]


def apply_upload_urls(indexed_files: list[tuple[int, Path]]) -> tuple[str, list[str]]:
    url = f"{BASE}/api/v4/file-urls/batch"

    payload = {
        "files": [{"name": path.name, "data_id": str(index)} for index, path in indexed_files],
        "model_version": MODEL_VERSION,
    }
    if MODEL_VERSION == "pipeline":
        payload["enable_formula"] = ENABLE_FORMULA
        payload["enable_table"] = ENABLE_TABLE
        payload["language"] = LANGUAGE
    if OUTPUT_FORMAT.lower() == "latex":
        payload["extra_formats"] = ["latex"]

    response = requests.post(url, headers=H_JSON, json=payload, timeout=60)
    payload_json = response.json()

    print("[apply] HTTP:", response.status_code)
    print("[apply] resp:", json.dumps(payload_json, ensure_ascii=False, indent=2)[:2000])

    if payload_json.get("code") != 0:
        die(
            f"申请上传URL失败：code={payload_json.get('code')} "
            f"msg={payload_json.get('msg')} trace_id={payload_json.get('trace_id')}"
        )

    batch_id = payload_json["data"]["batch_id"]
    file_urls = payload_json["data"]["file_urls"]
    if len(file_urls) != len(indexed_files):
        die(f"file_urls数量不匹配：期望{len(indexed_files)}，实际{len(file_urls)}")
    return batch_id, file_urls


def upload_put(indexed_files: list[tuple[int, Path]], file_urls: list[str]) -> None:
    for (index, path), url in zip(indexed_files, file_urls):
        print(f"[upload] PUT {path.name} (id={index})")
        with open(path, "rb") as handle:
            response = requests.put(url, data=handle, timeout=600)

        print(f"[upload] {path.name} HTTP:", response.status_code)
        if not (200 <= response.status_code < 300):
            die(f"上传失败：{path.name} HTTP {response.status_code} text={response.text[:200]}")

    print("[upload] ✅ 上传完成（系统会自动提交解析任务）")


def poll_batch(
    batch_id: str,
    target_names: list[str],
    interval: int = 3,
    timeout_sec: int = 1200,
) -> dict[str, dict]:
    url = f"{BASE}/api/v4/extract-results/batch/{batch_id}"
    started_at = time.time()
    done = {name: None for name in target_names}

    while True:
        response = requests.get(url, headers=H_JSON, timeout=60)
        payload_json = response.json()

        if payload_json.get("code") != 0:
            die(
                f"查询失败：code={payload_json.get('code')} "
                f"msg={payload_json.get('msg')} trace_id={payload_json.get('trace_id')}"
            )

        results = payload_json["data"]["extract_result"]
        by_name = {item.get("file_name"): item for item in results if item.get("file_name")}

        for name in target_names:
            item = by_name.get(name)
            if not item:
                continue

            state = item.get("state")
            progress = item.get("extract_progress") or {}
            extracted_pages = progress.get("extracted_pages")
            total_pages = progress.get("total_pages")
            print(f"[poll] {name}: state={state} pages={extracted_pages}/{total_pages}")

            if state in ("done", "failed"):
                done[name] = item

        if all(done.values()):
            return done  # type: ignore[return-value]

        if time.time() - started_at > timeout_sec:
            die(f"轮询超时（>{timeout_sec}s） batch_id={batch_id}")

        time.sleep(interval)


def pick_largest_file(paths: list[Path]) -> Path | None:
    if not paths:
        return None
    return max(paths, key=lambda path: path.stat().st_size)


def download_unzip_and_export(index: int, item: dict) -> str | None:
    file_name = item.get("file_name", f"{index}.pdf")
    state = item.get("state")

    out_root = OUT_BASE / str(index) / str(index)
    txt_dir = out_root / "txt"
    out_root.mkdir(parents=True, exist_ok=True)
    txt_dir.mkdir(parents=True, exist_ok=True)

    if state == "failed":
        print(f"[final] {file_name} FAILED: {item.get('err_msg')}")
        return None

    zip_url = item.get("full_zip_url")
    if not zip_url:
        print(f"[final] {file_name} done but no full_zip_url")
        return None

    zip_path = out_root / f"{index}.zip"
    print(f"[download] {file_name} -> {zip_path}")
    with requests.get(zip_url, stream=True, timeout=600) as response:
        if not (200 <= response.status_code < 300):
            die(f"下载失败：{file_name} HTTP {response.status_code}")

        with open(zip_path, "wb") as handle:
            for chunk in response.iter_content(chunk_size=1024 * 1024):
                if chunk:
                    handle.write(chunk)

    with zipfile.ZipFile(zip_path, "r") as archive:
        archive.extractall(out_root)
        names = archive.namelist()

    print(f"[unzip] -> {out_root}")
    for name in names[:30]:
        print("  -", name)

    if OUTPUT_FORMAT.lower() == "latex":
        candidates = sorted(out_root.rglob("*.tex"))
        main_file = pick_largest_file(candidates)
        if not main_file:
            print("[export] ⚠️ 没找到 .tex，尝试兜底导出 md")
            md_main = pick_largest_file(sorted(out_root.rglob("*.md")))
            if md_main is None:
                return None
            out_path = txt_dir / f"{index}.md"
            shutil.copy2(md_main, out_path)
            print("✅ 兜底导出:", out_path)
            return str(out_path)

        out_path = txt_dir / f"{index}.tex"
        shutil.copy2(main_file, out_path)
        print("✅ 导出主LaTeX:", out_path, "| source:", main_file)
        return str(out_path)

    candidates = sorted(out_root.rglob("*.md"))
    main_file = pick_largest_file(candidates)
    if main_file is None:
        print("[export] ⚠️ 没找到 .md")
        return None

    out_path = txt_dir / f"{index}.md"
    shutil.copy2(main_file, out_path)
    print("✅ 导出主Markdown:", out_path, "| source:", main_file)
    return str(out_path)


def main() -> None:
    ensure_dirs()
    print_environment_info()

    print("\n" + "=" * 80)
    print("PROJECT_ROOT =", PROJECT_ROOT)
    print("PDF_DIR      =", PDF_DIR)
    print("OUT_BASE     =", OUT_BASE)
    print("START_N      =", "AUTO" if START_N is None else START_N)
    print("END_N        =", "AUTO" if END_N is None else END_N)
    print("OUTPUT_FORMAT=", OUTPUT_FORMAT)
    print("MODEL_VERSION=", MODEL_VERSION)
    print("RENAME_PDFS_BEFORE_RUN =", RENAME_PDFS_BEFORE_RUN)
    print("=" * 80)

    if RENAME_PDFS_BEFORE_RUN:
        indexed_files = rename_pdfs_sequentially(PDF_DIR)
    else:
        indexed_files = build_pdf_inventory()
    indexed_files = resolve_pdf_range(indexed_files)

    batch_id, file_urls = apply_upload_urls(indexed_files)
    print("batch_id =", batch_id)

    upload_put(indexed_files, file_urls)

    done_map = poll_batch(
        batch_id=batch_id,
        target_names=[path.name for _, path in indexed_files],
        interval=POLL_INTERVAL,
        timeout_sec=POLL_TIMEOUT_SEC,
    )

    print("\n" + "=" * 90)
    print("[done] 开始下载 / 解压 / 导出主文件到固定目录结构...")

    exports: dict[str, str | None] = {}
    name_to_index = {path.name: index for index, path in indexed_files}

    for file_name, item in done_map.items():
        index = name_to_index.get(file_name)
        if index is None:
            continue
        print("\n" + "-" * 90)
        print(f"[final] {file_name} -> state={item.get('state')} -> index={index}")
        exports[file_name] = download_unzip_and_export(index, item)

    print("\n✅ 全部完成")
    print("输出根目录：", OUT_BASE)
    print("主文件导出清单：")
    print(json.dumps(exports, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
