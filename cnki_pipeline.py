from __future__ import annotations

import csv
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

import requests
from selenium import webdriver
from selenium.common.exceptions import StaleElementReferenceException, TimeoutException
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from webdriver_manager.chrome import ChromeDriverManager

from config_cnki import cfg


RESULT_ROW_LOCATORS = [
    (By.CSS_SELECTOR, "#gridTable tbody tr"),
    (By.CSS_SELECTOR, "#gridTable tr"),
    (By.XPATH, "//table[@id='gridTable']//tr[td]"),
    (By.XPATH, "//tr[td//a[contains(@class,'fz14')]]"),
]

ROW_TITLE_LOCATORS = [
    (By.CSS_SELECTOR, "a.fz14"),
    (By.XPATH, ".//td[2]//a[1]"),
    (By.XPATH, ".//a[contains(@class,'fz14')]"),
    (By.XPATH, ".//a[1]"),
]

ROW_AUTHOR_LOCATORS = [
    (By.XPATH, ".//td[3]//a"),
    (By.XPATH, ".//*[contains(@class,'author')]//a"),
    (By.XPATH, ".//*[contains(@class,'author')]"),
]

ROW_SOURCE_LOCATORS = [
    (By.CSS_SELECTOR, "td.source"),
    (By.XPATH, ".//td[4]//a[1]"),
    (By.XPATH, ".//*[contains(@class,'source')]//a[1]"),
    (By.XPATH, ".//*[contains(@class,'source')]"),
]

ROW_DATE_LOCATORS = [
    (By.CSS_SELECTOR, "td.date"),
    (By.XPATH, ".//td[5]"),
    (By.XPATH, ".//*[contains(@class,'date')]"),
    (By.XPATH, ".//*[contains(@class,'year')]"),
]

ROW_DB_LOCATORS = [
    (By.CSS_SELECTOR, "td.data"),
    (By.XPATH, ".//td[6]"),
    (By.XPATH, ".//*[contains(@class,'data')]"),
]

ROW_CITED_LOCATORS = [
    (By.CSS_SELECTOR, "td.quote"),
    (By.XPATH, ".//td[contains(@class,'quote')]"),
]

ROW_DOWNLOAD_COUNT_LOCATORS = [
    (By.CSS_SELECTOR, "td.download"),
    (By.XPATH, ".//td[contains(@class,'download')]"),
]

ROW_DOWNLOAD_LINK_LOCATORS = [
    (By.CSS_SELECTOR, "a.downloadlink"),
    (By.XPATH, ".//a[contains(@class,'downloadlink')]"),
]

ROW_FILENAME_LOCATORS = [
    (By.CSS_SELECTOR, "[data-filename]"),
    (By.XPATH, ".//*[@data-filename]"),
]

TITLE_LINK_LOCATORS = [
    (By.CSS_SELECTOR, "a.fz14"),
    (By.XPATH, "//a[contains(@class,'fz14')]"),
    (By.XPATH, "//td[2]//a[1]"),
]

PAGE_MARK_LOCATORS = [
    (By.ID, "countPageMark"),
    (By.CSS_SELECTOR, ".countPageMark"),
    (By.XPATH, "//*[contains(@class,'countPageMark')]"),
]

TOTAL_COUNT_LOCATORS = [
    (By.XPATH, "//*[@id='countPageDiv']//em"),
    (By.XPATH, "//*[contains(@id,'countPageDiv')]//em"),
]

NEXT_PAGE_LOCATORS = [
    (By.ID, "PageNext"),
    (By.CSS_SELECTOR, "a.next"),
    (By.CSS_SELECTOR, ".next"),
    (By.XPATH, "//a[contains(.,'下一页')]"),
    (By.XPATH, "//a[contains(@class,'next')]"),
]

DETAIL_TITLE_LOCATORS = [
    (By.CSS_SELECTOR, ".doc-top h1"),
    (By.CSS_SELECTOR, ".doc h1"),
    (By.XPATH, "//h1[contains(@class,'xx_title')]"),
    (By.XPATH, "//h1[contains(@class,'detail')]"),
    (By.XPATH, "//div[contains(@class,'title')]//h1"),
    (By.XPATH, "//h1"),
]

DETAIL_ABSTRACT_LOCATORS = [
    (By.ID, "ChDivSummary"),
    (By.CSS_SELECTOR, ".abstract-text"),
    (By.CSS_SELECTOR, ".abstract-content"),
    (By.CSS_SELECTOR, ".xx_font"),
    (By.XPATH, "//*[contains(@class,'abstract')]"),
    (By.XPATH, "//*[contains(@id,'Summary')]"),
    (By.XPATH, "//*[contains(text(),'摘要')]/following-sibling::*[1]"),
    (By.XPATH, "//*[contains(text(),'摘要')]/parent::*"),
]

DETAIL_AUTHOR_LOCATORS = [
    (By.CSS_SELECTOR, "#authorpart a"),
    (By.XPATH, "//*[contains(@class,'author')]//a"),
    (By.XPATH, "//*[contains(@id,'author')]//a"),
    (By.XPATH, "//*[contains(text(),'作者')]/following-sibling::*//a"),
]

DETAIL_KEYWORD_LOCATORS = [
    (By.CSS_SELECTOR, "p.keywords"),
    (By.XPATH, "//*[contains(text(),'关键词')]/following-sibling::*"),
    (By.XPATH, "//*[contains(@class,'keyword')]"),
]

DOWNLOAD_LOCATORS = [
    (By.ID, "pdfDown"),
    (By.CSS_SELECTOR, "a#pdfDown"),
    (By.CSS_SELECTOR, ".btn-dlpdf a"),
    (By.XPATH, "//a[contains(.,'PDF下载')]"),
    (By.XPATH, "//button[contains(.,'PDF下载')]"),
    (By.XPATH, "//a[contains(.,'下载PDF')]"),
    (By.XPATH, "//a[contains(.,'整本下载')]"),
    (By.XPATH, "//a[contains(@href,'.pdf')]"),
    (By.XPATH, "//a[contains(@href,'download')]"),
    (By.XPATH, "//a[contains(@class,'download')]"),
]

DEFAULT_METADATA_FIELDS = [
    "page_no",
    "paper_id",
    "title",
    "authors",
    "source",
    "pub_date",
    "year",
    "database",
    "cited_count",
    "download_count",
    "abstract",
    "keywords",
    "doi",
    "detail_url",
    "pdf_order_url",
    "pdf_file",
    "download_status",
]

_CNKI_EFFECTIVE_NETWORK_MODE = "auto"


def print_environment_info() -> None:
    print("=" * 80)
    print("Python 可执行文件:", sys.executable)
    print("Python 版本:", sys.version.replace("\n", " "))
    print("当前工作目录:", os.getcwd())
    print("=" * 80)

    packages = [
        ("requests", "requests"),
        ("selenium", "selenium"),
        ("webdriver-manager", "webdriver_manager"),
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


def ensure_dirs() -> None:
    cfg.BASE_DIR.mkdir(parents=True, exist_ok=True)
    cfg.PDF_DIR.mkdir(parents=True, exist_ok=True)
    cfg.TEMP_PROFILE_PARENT.mkdir(parents=True, exist_ok=True)
    cfg.PROFILE_DIR.mkdir(parents=True, exist_ok=True)


def sanitize_filename(text: str, maxlen: int = 120) -> str:
    text = re.sub(r'[\\/:*?"<>|]+', "_", str(text))
    text = re.sub(r"\s+", " ", text).strip(" ._")
    return (text or "untitled")[:maxlen]


def expected_pdf_stem(paper_id: str, title: str) -> str:
    return sanitize_filename(f"{paper_id}_{title}" if paper_id else title)


def find_existing_pdf(paper_id: str, title: str, pdf_file: str = "") -> Path | None:
    if pdf_file:
        candidate = Path(pdf_file).expanduser()
        if candidate.is_file() and candidate.suffix.lower() == ".pdf" and candidate.stat().st_size > 0:
            return candidate.resolve()

    stem = expected_pdf_stem(paper_id, title)
    exact = cfg.PDF_DIR / f"{stem}.pdf"
    if exact.is_file() and exact.stat().st_size > 0:
        return exact.resolve()

    for candidate in sorted(cfg.PDF_DIR.glob(f"{stem}_*.pdf")):
        if candidate.is_file() and candidate.stat().st_size > 0:
            return candidate.resolve()

    rename_map = cfg.BASE_DIR / "cnki_rename_map.csv"
    if rename_map.exists():
        try:
            with rename_map.open("r", encoding="utf-8-sig", newline="") as handle:
                for row in csv.DictReader(handle):
                    same_paper_id = paper_id and clean_text(row.get("paper_id")) == paper_id
                    same_title = title and clean_text(row.get("title")) == clean_text(title)
                    if not (same_paper_id if paper_id else same_title):
                        continue
                    candidate = cfg.PDF_DIR / clean_text(row.get("new_pdf"))
                    if candidate.is_file() and candidate.stat().st_size > 0:
                        return candidate.resolve()
        except Exception:
            pass
    return None


def clean_text(text: str | None) -> str:
    if text is None:
        return ""
    text = str(text).replace("\xa0", " ")
    text = re.sub(r"\s+", " ", text).strip()
    return text


def clean_abstract(text: str) -> str:
    text = clean_text(text)
    text = re.sub(r"^(摘要|摘\s*要)\s*[:：]?\s*", "", text)
    return text


def prompt_user(message: str) -> None:
    print("\n" + "=" * 80)
    print(message)
    print("=" * 80)
    input(">>> 完成后按回车继续 ... ")


def safe_get(driver: webdriver.Chrome, url: str, label: str = "页面") -> bool:
    try:
        driver.get(url)
        return True
    except TimeoutException:
        print(f"⚠️ 打开{label}超时，但浏览器可能仍在加载: {url}")
        try:
            driver.execute_script("window.stop();")
        except Exception:
            pass
        return False


def parse_version_tuple(text: str) -> tuple[int, ...]:
    parts = []
    for token in re.findall(r"\d+", text):
        try:
            parts.append(int(token))
        except Exception:
            continue
    return tuple(parts)


def detect_chrome_version() -> str:
    chrome_binary = Path(cfg.CHROME_BINARY)
    if not chrome_binary.exists():
        return ""

    try:
        result = subprocess.run(
            [str(chrome_binary), "--version"],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        return clean_text(result.stdout or result.stderr)
    except Exception:
        return ""


def resolve_local_chromedriver() -> str | None:
    env_path = clean_text(os.getenv("CHROMEDRIVER") or os.getenv("CHROMEDRIVER_PATH"))
    if env_path and Path(env_path).exists():
        return env_path

    if cfg.CHROMEDRIVER_PATH and Path(cfg.CHROMEDRIVER_PATH).exists():
        return str(cfg.CHROMEDRIVER_PATH)

    chrome_version_text = detect_chrome_version()
    chrome_version = parse_version_tuple(chrome_version_text)
    chrome_major = chrome_version[0] if chrome_version else None

    cache_root = Path.home() / ".wdm" / "drivers" / "chromedriver" / "mac64"
    if not cache_root.exists():
        return None

    candidates: list[tuple[tuple[int, ...], str]] = []
    for path in cache_root.glob("*/chromedriver-mac-arm64/chromedriver"):
        if not path.is_file():
            continue
        version_tuple = parse_version_tuple(str(path.parent.parent.name))
        candidates.append((version_tuple, str(path)))

    if not candidates:
        return None

    if chrome_major is not None:
        same_major = [item for item in candidates if item[0] and item[0][0] == chrome_major]
        if same_major:
            same_major.sort(key=lambda item: item[0], reverse=True)
            return same_major[0][1]

    candidates.sort(key=lambda item: item[0], reverse=True)
    return candidates[0][1]


def resolve_cnki_hosts_via_campus_dns() -> dict[str, str]:
    global _CNKI_EFFECTIVE_NETWORK_MODE

    mode = clean_text(getattr(cfg, "CNKI_NETWORK_MODE", "auto")).lower()
    if mode not in {"auto", "campus", "offcampus"}:
        mode = "auto"

    if mode == "offcampus":
        _CNKI_EFFECTIVE_NETWORK_MODE = "offcampus"
        return {}

    if not cfg.USE_CAMPUS_DNS_FOR_CNKI:
        _CNKI_EFFECTIVE_NETWORK_MODE = "campus" if mode == "campus" else "offcampus"
        return {}

    mappings: dict[str, str] = {}
    for host in cfg.CNKI_DIRECT_HOSTS:
        try:
            result = subprocess.run(
                [
                    "dig",
                    "+short",
                    "+time=3",
                    "+tries=1",
                    f"@{cfg.CAMPUS_DNS_SERVER}",
                    host,
                    "A",
                ],
                capture_output=True,
                text=True,
                timeout=5,
                check=False,
            )
            addresses = [
                line.strip()
                for line in result.stdout.splitlines()
                if re.fullmatch(r"\d{1,3}(?:\.\d{1,3}){3}", line.strip())
            ]
            if addresses:
                mappings[host] = addresses[0]
        except Exception:
            continue
    if mappings:
        _CNKI_EFFECTIVE_NETWORK_MODE = "campus"
    elif mode == "auto":
        _CNKI_EFFECTIVE_NETWORK_MODE = "offcampus"
    else:
        _CNKI_EFFECTIVE_NETWORK_MODE = "campus"
    return mappings


def get_home_url() -> str:
    mode = clean_text(getattr(cfg, "CNKI_NETWORK_MODE", "auto")).lower()
    if mode == "offcampus" or _CNKI_EFFECTIVE_NETWORK_MODE == "offcampus":
        return getattr(cfg, "OFFCAMPUS_HOME_URL", cfg.HOME_URL)
    return cfg.HOME_URL


def start_driver() -> tuple[webdriver.Chrome, Path | None]:
    temp_profile_dir: Path | None = None
    cfg.PDF_DIR.mkdir(parents=True, exist_ok=True)
    cfg.TEMP_PROFILE_PARENT.mkdir(parents=True, exist_ok=True)

    if cfg.USE_TEMP_PROFILE:
        temp_profile_dir = Path(
            tempfile.mkdtemp(prefix="cnki_profile_", dir=str(cfg.TEMP_PROFILE_PARENT))
        ).resolve()
        profile_dir = temp_profile_dir
    else:
        profile_dir = cfg.PROFILE_DIR.resolve()
        profile_dir.mkdir(parents=True, exist_ok=True)

    opts = Options()
    opts.page_load_strategy = getattr(cfg, "PAGE_LOAD_STRATEGY", "eager")
    if cfg.HEADLESS:
        opts.add_argument("--headless=new")

    if Path(cfg.CHROME_BINARY).exists():
        opts.binary_location = str(cfg.CHROME_BINARY)

    opts.add_argument(f"--user-data-dir={profile_dir}")
    opts.add_argument("--profile-directory=Default")
    opts.add_argument("--start-maximized")
    opts.add_argument("--window-size=1600,1200")
    opts.add_argument("--disable-blink-features=AutomationControlled")
    opts.add_argument("--disable-popup-blocking")
    opts.add_argument("--no-sandbox")
    opts.add_argument("--disable-dev-shm-usage")
    opts.add_argument("--ignore-certificate-errors")
    opts.add_argument("--allow-running-insecure-content")
    campus_mappings = resolve_cnki_hosts_via_campus_dns()
    if campus_mappings:
        rules = ", ".join(f"MAP {host} {ip}" for host, ip in campus_mappings.items())
        opts.add_argument(f"--host-resolver-rules={rules}")
        print(
            f"✅ 已为当前 Chrome 注入 {len(campus_mappings)} 条校园网 CNKI DNS 映射"
            f"（DNS: {cfg.CAMPUS_DNS_SERVER}）"
        )
    elif cfg.USE_CAMPUS_DNS_FOR_CNKI and getattr(cfg, "CNKI_NETWORK_MODE", "auto") != "offcampus":
        print(f"⚠️ 无法从校园网 DNS {cfg.CAMPUS_DNS_SERVER} 获取 CNKI 映射。")
        if _CNKI_EFFECTIVE_NETWORK_MODE == "offcampus":
            print("ℹ️ 当前将改用 CNKI 校外/海外入口:", get_home_url())

    if cfg.DISABLE_PROXY:
        opts.add_argument("--no-proxy-server")
        opts.add_argument("--proxy-server=direct://")
        opts.add_argument("--proxy-bypass-list=*")

    prefs = {
        "download.default_directory": str(cfg.PDF_DIR.resolve()),
        "download.prompt_for_download": False,
        "download.directory_upgrade": True,
        "plugins.always_open_pdf_externally": True,
        "profile.default_content_settings.popups": 0,
    }
    opts.add_experimental_option("prefs", prefs)
    opts.add_experimental_option("excludeSwitches", ["enable-automation"])
    opts.add_experimental_option("useAutomationExtension", False)

    if cfg.CLEAR_PROXY_ENV:
        for key in (
            "http_proxy",
            "https_proxy",
            "HTTP_PROXY",
            "HTTPS_PROXY",
            "all_proxy",
            "ALL_PROXY",
        ):
            os.environ.pop(key, None)

    driver_path = resolve_local_chromedriver()
    if driver_path:
        print("✅ 使用本地 ChromeDriver:", driver_path)
        service = Service(driver_path)
    else:
        print("⚠️ 未找到本地 ChromeDriver，回退到 webdriver_manager 联网下载。")
        service = Service(ChromeDriverManager().install())

    driver = webdriver.Chrome(service=service, options=opts)
    driver.set_page_load_timeout(cfg.PAGE_TIMEOUT_S)
    driver.execute_cdp_cmd(
        "Page.addScriptToEvaluateOnNewDocument",
        {
            "source": (
                "Object.defineProperty(navigator, 'webdriver', "
                "{get: () => undefined});"
            )
        },
    )

    for command in ("Page.setDownloadBehavior", "Browser.setDownloadBehavior"):
        try:
            driver.execute_cdp_cmd(
                command,
                {"behavior": "allow", "downloadPath": str(cfg.PDF_DIR.resolve())},
            )
        except Exception:
            pass

    return driver, temp_profile_dir


def find_elements_first_available(root: Any, locators: list[tuple[str, str]]) -> list[Any]:
    for by, value in locators:
        try:
            elements = root.find_elements(by, value)
            if elements:
                return elements
        except Exception:
            continue
    return []


def find_first(root: Any, locators: list[tuple[str, str]]) -> Any | None:
    elements = find_elements_first_available(root, locators)
    return elements[0] if elements else None


def element_text(element: Any | None) -> str:
    if element is None:
        return ""
    try:
        text = element.text
        if not text:
            text = element.get_attribute("innerText") or ""
        return clean_text(text)
    except StaleElementReferenceException:
        return ""


def texts_from_locators(root: Any, locators: list[tuple[str, str]]) -> list[str]:
    elements = find_elements_first_available(root, locators)
    values = [element_text(element) for element in elements]
    return [value for value in values if value]


def unique_join(values: list[str], sep: str = ", ") -> str:
    seen: list[str] = []
    for value in values:
        value = clean_text(value)
        if value and value not in seen:
            seen.append(value)
    return sep.join(seen)


def switch_to_context_with(driver: webdriver.Chrome, locators: list[tuple[str, str]]) -> bool:
    driver.switch_to.default_content()
    if find_elements_first_available(driver, locators):
        return True

    frames = driver.find_elements(By.TAG_NAME, "iframe")
    for frame in frames:
        driver.switch_to.default_content()
        try:
            driver.switch_to.frame(frame)
        except Exception:
            continue
        if find_elements_first_available(driver, locators):
            return True

    driver.switch_to.default_content()
    return False


def wait_for_results_page(driver: webdriver.Chrome, timeout: int = 20) -> bool:
    end_at = time.time() + timeout
    while time.time() < end_at:
        if switch_to_context_with(driver, RESULT_ROW_LOCATORS + TITLE_LINK_LOCATORS + PAGE_MARK_LOCATORS):
            return True
        time.sleep(1)
    return False


def wait_for_detail_page(driver: webdriver.Chrome, timeout: int = 20) -> bool:
    end_at = time.time() + timeout
    while time.time() < end_at:
        if switch_to_context_with(driver, DETAIL_TITLE_LOCATORS + DETAIL_ABSTRACT_LOCATORS):
            return True
        time.sleep(1)
    return False


def safe_click(driver: webdriver.Chrome, element: Any) -> bool:
    try:
        driver.execute_script("arguments[0].scrollIntoView({block:'center'});", element)
        time.sleep(0.3)
        element.click()
        return True
    except Exception:
        try:
            driver.execute_script("arguments[0].click();", element)
            return True
        except Exception:
            return False


def click_result_control(driver: webdriver.Chrome, labels: list[str]) -> bool:
    switch_to_context_with(driver, RESULT_ROW_LOCATORS + TITLE_LINK_LOCATORS + PAGE_MARK_LOCATORS)
    for label in labels:
        locators = [
            (By.XPATH, f"//a[normalize-space()='{label}']"),
            (By.XPATH, f"//span[normalize-space()='{label}']"),
            (By.XPATH, f"//label[contains(normalize-space(.),'{label}')]"),
            (By.XPATH, f"//*[contains(@class,'sort') and contains(normalize-space(.),'{label}')]"),
            (By.XPATH, f"//*[contains(@class,'filter') and contains(normalize-space(.),'{label}')]"),
        ]
        for locator in locators:
            for element in find_elements_first_available(driver, [locator])[:5]:
                if safe_click(driver, element):
                    time.sleep(2)
                    return wait_for_results_page(driver, timeout=cfg.PAGE_TIMEOUT_S)
    return False


def click_precise_result_control(
    driver: webdriver.Chrome,
    locators: list[tuple[str, str]],
) -> bool:
    switch_to_context_with(driver, RESULT_ROW_LOCATORS + TITLE_LINK_LOCATORS + PAGE_MARK_LOCATORS)
    element = find_first(driver, locators)
    if element is None or not safe_click(driver, element):
        return False
    time.sleep(2)
    return wait_for_results_page(driver, timeout=cfg.PAGE_TIMEOUT_S)


def apply_scholarly_filter(driver: webdriver.Chrome) -> bool:
    return click_precise_result_control(
        driver,
        [
            (By.CSS_SELECTOR, "a[name='classify'][resource='JOURNAL']"),
            (By.XPATH, "//a[@name='classify' and @resource='JOURNAL']"),
        ],
    )


def apply_pku_core_filter(driver: webdriver.Chrome) -> bool:
    return click_precise_result_control(
        driver,
        [
            (By.CSS_SELECTOR, "input[title='北大核心']"),
            (By.XPATH, "//input[@title='北大核心']"),
            (By.XPATH, "//a[@title='北大核心']"),
        ],
    )


def apply_citation_sort(driver: webdriver.Chrome) -> bool:
    return click_precise_result_control(
        driver,
        [
            (By.CSS_SELECTOR, "#orderList li[data-sort='CF']"),
            (By.XPATH, "//*[@id='orderList']//*[@data-sort='CF']"),
            (By.CSS_SELECTOR, "input[type='radio'][name='order'][value='CF']"),
        ],
    )


def apply_result_preferences(driver: webdriver.Chrome) -> None:
    preferences = [
        (
            cfg.PKU_CORE_ONLY,
            "北大核心筛选",
            apply_pku_core_filter,
            "请在浏览器中手动勾选“北大核心”，然后回车继续。",
        ),
        (
            cfg.SCHOLARLY_ONLY,
            "学术期刊筛选",
            apply_scholarly_filter,
            "请在浏览器中手动选择“学术期刊”，然后回车继续。",
        ),
        (
            cfg.SORT_BY_CITATION,
            "被引排序",
            apply_citation_sort,
            "请在浏览器中手动选择按“被引”排序，然后回车继续。",
        ),
    ]

    for enabled, name, action, fallback_message in preferences:
        if not enabled:
            continue
        print(f"正在尝试自动应用: {name}")
        if action(driver):
            print(f"✅ 已应用: {name}")
        else:
            prompt_user(f"自动应用{name}失败。\n{fallback_message}")


def extract_year(text: str | None) -> str:
    text = clean_text(text)
    match = re.search(r"(19|20)\d{2}", text)
    return match.group(0) if match else ""


def in_year_range(text: str | None) -> bool:
    if cfg.START_YEAR is None and cfg.END_YEAR is None:
        return True

    year_text = extract_year(text)
    if not year_text:
        return True

    year = int(year_text)
    if cfg.START_YEAR is not None and year < cfg.START_YEAR:
        return False
    if cfg.END_YEAR is not None and year > cfg.END_YEAR:
        return False
    return True


def parse_total_pages(driver: webdriver.Chrome) -> int | None:
    marker = element_text(find_first(driver, PAGE_MARK_LOCATORS))
    if marker:
        match = re.search(r"(\d+)\s*/\s*(\d+)", marker)
        if match:
            return int(match.group(2))

    total_text = element_text(find_first(driver, TOTAL_COUNT_LOCATORS))
    if total_text:
        digits = re.sub(r"\D", "", total_text)
        if digits:
            total = int(digits)
            return max(1, math.ceil(total / max(cfg.ROWS_PER_PAGE, 1)))

    return None


def parse_total_results(driver: webdriver.Chrome) -> int | None:
    texts: list[str] = []
    total_text = element_text(find_first(driver, TOTAL_COUNT_LOCATORS))
    if total_text:
        texts.append(total_text)

    try:
        texts.append(clean_text(driver.find_element(By.TAG_NAME, "body").text))
    except Exception:
        pass

    patterns = [
        r"共\s*(?:找到|检索到)?\s*([\d,，]+)\s*(?:条|篇)",
        r"(?:找到|检索到)\s*([\d,，]+)\s*(?:条|篇)",
        r"([\d,，]+)\s*(?:条|篇)\s*结果",
    ]
    for text in texts:
        for pattern in patterns:
            match = re.search(pattern, text)
            if not match:
                continue
            digits = re.sub(r"\D", "", match.group(1))
            if digits:
                return int(digits)
    return None


def paper_id_from_url(url: str) -> str:
    url = clean_text(url)
    if not url:
        return ""

    parsed = urlparse(url)
    params = parse_qs(parsed.query)
    for key in ("filename", "FileName", "fileName"):
        if params.get(key):
            return clean_text(params[key][0])

    return ""


def extract_label_value(body_text: str, label: str) -> str:
    patterns = [
        rf"{label}\s*[:：]\s*([^\n]+)",
        rf"{label}\s+([^\n]+)",
    ]
    for pattern in patterns:
        match = re.search(pattern, body_text, flags=re.IGNORECASE)
        if match:
            return clean_text(match.group(1))
    return ""


def extract_doi(body_text: str) -> str:
    match = re.search(r"10\.\d{4,9}/[-._;()/:A-Z0-9]+", body_text, flags=re.IGNORECASE)
    return clean_text(match.group(0)) if match else ""


def parse_cnki_venue_header(text: str) -> dict[str, str]:
    text = clean_text(text).split("查看该刊数据库收录来源", 1)[0].strip()
    info = {
        "venue_header": text,
        "source": "",
        "year": "",
        "volume": "",
        "issue": "",
        "pages": "",
    }
    match = re.search(
        r"^(.*?)\s*\.\s*((?:19|20)\d{2})"
        r"(?:\s*,\s*([A-Za-z0-9]+))?"
        r"(?:\s*\(([^)]+)\))?"
        r"(?:\s*:\s*([0-9]+(?:\s*[-–—]\s*[0-9]+)?))?",
        text,
    )
    if match:
        info.update(
            {
                "source": clean_text(match.group(1)),
                "year": clean_text(match.group(2)),
                "volume": clean_text(match.group(3)),
                "issue": clean_text(match.group(4)),
                "pages": re.sub(r"\s+", "", clean_text(match.group(5))),
            }
        )
    return info


def build_session_from_driver(driver: webdriver.Chrome) -> requests.Session:
    session = requests.Session()

    try:
        user_agent = driver.execute_script("return navigator.userAgent;")
        if user_agent:
            session.headers.update({"User-Agent": user_agent})
    except Exception:
        pass

    for cookie in driver.get_cookies():
        session.cookies.set(cookie.get("name"), cookie.get("value"))

    return session


def direct_download_with_requests(
    driver: webdriver.Chrome,
    url: str,
    referer: str,
    target_stem: str,
) -> str:
    session = build_session_from_driver(driver)
    headers = {"Referer": referer}
    response = session.get(url, headers=headers, stream=True, timeout=120, allow_redirects=True)

    content_type = (response.headers.get("Content-Type") or "").lower()
    content_disposition = (response.headers.get("Content-Disposition") or "").lower()
    is_pdf = ".pdf" in url.lower() or "pdf" in content_type or ".pdf" in content_disposition
    if not is_pdf:
        response.close()
        return ""

    tmp_path = cfg.PDF_DIR / f".tmp_{int(time.time() * 1000)}.pdf"
    with open(tmp_path, "wb") as handle:
        for chunk in response.iter_content(chunk_size=1024 * 256):
            if chunk:
                handle.write(chunk)
    response.close()

    final_path = make_unique_path(cfg.PDF_DIR / f"{target_stem}.pdf")
    tmp_path.replace(final_path)
    return str(final_path)


def download_snapshot() -> dict[str, int]:
    snapshot: dict[str, int] = {}
    for path in cfg.PDF_DIR.iterdir():
        if path.is_file():
            snapshot[path.name] = path.stat().st_mtime_ns
    return snapshot


def wait_for_new_download(before: dict[str, int], timeout: int) -> Path | None:
    end_at = time.time() + timeout
    while time.time() < end_at:
        current_files = [path for path in cfg.PDF_DIR.iterdir() if path.is_file()]
        incomplete = [
            path
            for path in current_files
            if path.name.endswith((".crdownload", ".part", ".tmp"))
        ]

        completed: list[Path] = []
        for path in current_files:
            if path.name.endswith((".crdownload", ".part", ".tmp")):
                continue
            current_stamp = path.stat().st_mtime_ns
            previous_stamp = before.get(path.name)
            if previous_stamp is None or current_stamp > previous_stamp:
                completed.append(path)

        if completed and not incomplete:
            return max(completed, key=lambda item: item.stat().st_mtime_ns)
        time.sleep(1)
    return None


def make_unique_path(path: Path) -> Path:
    if not path.exists():
        return path

    stem = path.stem
    suffix = path.suffix
    counter = 2
    while True:
        candidate = path.with_name(f"{stem}_{counter}{suffix}")
        if not candidate.exists():
            return candidate
        counter += 1


def rename_downloaded_file(path: Path, paper_id: str, title: str) -> Path:
    stem = sanitize_filename(f"{paper_id}_{title}" if paper_id else title)
    target = make_unique_path(cfg.PDF_DIR / f"{stem}{path.suffix.lower()}")
    if path.resolve() == target.resolve():
        return path
    path.replace(target)
    return target


def score_download_target(label: str, href: str) -> int:
    label_upper = label.upper()
    href_lower = href.lower()
    score = 0
    if "PDF" in label_upper:
        score += 100
    if "整本下载" in label:
        score += 80
    if ".pdf" in href_lower:
        score += 60
    if "download" in href_lower:
        score += 40
    if "CAJ" in label_upper:
        score -= 30
    return score


def close_extra_windows(
    driver: webdriver.Chrome,
    before_handles: set[str],
    return_handle: str,
) -> None:
    for handle in [item for item in driver.window_handles if item not in before_handles]:
        try:
            driver.switch_to.window(handle)
            driver.close()
        except Exception:
            pass
    try:
        driver.switch_to.window(return_handle)
    except Exception:
        pass


def attempt_download_click(
    driver: webdriver.Chrome,
    element: Any,
    label: str,
    href: str,
    target_stem: str,
) -> tuple[str, str]:
    if cfg.PREFER_PDF_ONLY and "CAJ" in label.upper() and "PDF" not in label.upper():
        return "", "skip_non_pdf_button"

    href_host = (urlparse(href).hostname or "").lower() if href else ""
    if (
        href
        and not href.lower().startswith("javascript")
        and href_host not in {"bar.cnki.net", "docdown.cnki.net", "download.cnki.net"}
    ):
        try:
            direct_path = direct_download_with_requests(
                driver=driver,
                url=href,
                referer=driver.current_url,
                target_stem=target_stem,
            )
            if direct_path:
                return direct_path, "downloaded"
        except Exception:
            pass

    before_files = download_snapshot()
    current_handle = driver.current_window_handle
    before_handles = set(driver.window_handles)

    if not safe_click(driver, element):
        return "", "click_failed"

    downloaded = wait_for_new_download(before_files, cfg.DOWNLOAD_WAIT_S)
    if downloaded is not None:
        close_extra_windows(driver, before_handles, current_handle)
        renamed = rename_downloaded_file(downloaded, paper_id="", title=target_stem)
        if renamed.suffix.lower() == ".pdf":
            return str(renamed), "downloaded"
        renamed.unlink(missing_ok=True)
        return "", f"rejected_non_pdf:{renamed.suffix.lower()}"

    extra_handles = [handle for handle in driver.window_handles if handle not in before_handles]
    for handle in extra_handles:
        try:
            driver.switch_to.window(handle)
            extra_url = clean_text(driver.current_url)
            if extra_url and not extra_url.lower().startswith("javascript"):
                try:
                    direct_path = direct_download_with_requests(
                        driver=driver,
                        url=extra_url,
                        referer=extra_url,
                        target_stem=target_stem,
                    )
                    if direct_path:
                        return direct_path, "downloaded_via_new_tab"
                except Exception:
                    pass
        finally:
            try:
                driver.close()
            except Exception:
                pass

    try:
        driver.switch_to.window(current_handle)
    except Exception:
        if before_handles:
            for handle in before_handles:
                try:
                    driver.switch_to.window(handle)
                    break
                except Exception:
                    continue
    return "", "download_timeout"


def download_pdf_for_current_page(driver: webdriver.Chrome, paper_id: str, title: str) -> tuple[str, str]:
    if not cfg.DOWNLOAD_PDFS:
        return "", "skip_disabled"

    existing = find_existing_pdf(paper_id, title)
    if existing is not None:
        return str(existing), "skip_existing"

    target_stem = expected_pdf_stem(paper_id, title)
    seen_targets: set[tuple[str, str]] = set()

    for in_frame in [False, True]:
        if in_frame:
            driver.switch_to.default_content()
            frames = driver.find_elements(By.TAG_NAME, "iframe")
            frame_iterable = list(range(len(frames)))
        else:
            frame_iterable = [-1]

        for frame_index in frame_iterable:
            driver.switch_to.default_content()
            if frame_index >= 0:
                try:
                    driver.switch_to.frame(driver.find_elements(By.TAG_NAME, "iframe")[frame_index])
                except Exception:
                    continue

            candidates: list[tuple[int, Any, str, str]] = []
            for locator in DOWNLOAD_LOCATORS:
                for element in find_elements_first_available(driver, [locator]):
                    label = element_text(element)
                    href = clean_text(element.get_attribute("href") or "")
                    key = (label, href)
                    if key in seen_targets:
                        continue
                    seen_targets.add(key)
                    if not label and not href:
                        continue
                    candidates.append((score_download_target(label, href), element, label, href))

            candidates.sort(key=lambda item: item[0], reverse=True)

            for _, element, label, href in candidates:
                path, status = attempt_download_click(
                    driver=driver,
                    element=element,
                    label=label,
                    href=href,
                    target_stem=target_stem,
                )
                if path or status.startswith("downloaded"):
                    return path, status

    return "", "download_not_found"


def collect_result_rows(driver: webdriver.Chrome, page_no: int) -> list[dict[str, Any]]:
    switch_to_context_with(driver, RESULT_ROW_LOCATORS + TITLE_LINK_LOCATORS)
    rows = find_elements_first_available(driver, RESULT_ROW_LOCATORS)
    results: list[dict[str, Any]] = []

    if rows:
        for row_index, row in enumerate(rows):
            title_element = find_first(row, ROW_TITLE_LOCATORS)
            title = element_text(title_element)
            if not title:
                continue

            href = clean_text(title_element.get_attribute("href") if title_element else "")
            authors = unique_join(texts_from_locators(row, ROW_AUTHOR_LOCATORS))
            source = element_text(find_first(row, ROW_SOURCE_LOCATORS))
            pub_date = element_text(find_first(row, ROW_DATE_LOCATORS))
            database = element_text(find_first(row, ROW_DB_LOCATORS))
            cited_match = re.search(r"\d+", element_text(find_first(row, ROW_CITED_LOCATORS)))
            download_match = re.search(
                r"\d+",
                element_text(find_first(row, ROW_DOWNLOAD_COUNT_LOCATORS)),
            )
            download_link = find_first(row, ROW_DOWNLOAD_LINK_LOCATORS)
            filename_element = find_first(row, ROW_FILENAME_LOCATORS)
            pdf_order_url = clean_text(
                download_link.get_attribute("href") if download_link else ""
            )
            paper_id = clean_text(
                filename_element.get_attribute("data-filename") if filename_element else ""
            )

            if not in_year_range(pub_date):
                continue

            results.append(
                {
                    "page_no": page_no,
                    "row_index": row_index,
                    "title": title,
                    "authors": authors,
                    "source": source,
                    "pub_date": pub_date,
                    "database": database,
                    "cited_count": int(cited_match.group(0)) if cited_match else 0,
                    "download_count": int(download_match.group(0)) if download_match else 0,
                    "detail_url": href,
                    "pdf_order_url": pdf_order_url,
                    "paper_id": paper_id or paper_id_from_url(href),
                }
            )
        return results

    links = find_elements_first_available(driver, TITLE_LINK_LOCATORS)
    for row_index, link in enumerate(links):
        title = element_text(link)
        if not title:
            continue

        href = clean_text(link.get_attribute("href") or "")
        results.append(
            {
                "page_no": page_no,
                "row_index": row_index,
                "title": title,
                "authors": "",
                "source": "",
                "pub_date": "",
                "database": "",
                "cited_count": 0,
                "download_count": 0,
                "detail_url": href,
                "pdf_order_url": "",
                "paper_id": paper_id_from_url(href),
            }
        )

    return results


def open_detail_page(driver: webdriver.Chrome, summary: dict[str, Any]) -> dict[str, Any]:
    nav: dict[str, Any] = {
        "results_handle": driver.current_window_handle,
        "handles_before": tuple(driver.window_handles),
        "mode": "same_tab",
    }

    detail_url = clean_text(summary.get("detail_url", ""))
    if detail_url and not detail_url.lower().startswith("javascript"):
        driver.switch_to.default_content()
        driver.execute_script("window.open(arguments[0], '_blank');", detail_url)
        end_at = time.time() + 10
        while time.time() < end_at:
            extra_handles = [
                handle for handle in driver.window_handles if handle not in nav["handles_before"]
            ]
            if extra_handles:
                driver.switch_to.window(extra_handles[-1])
                nav["mode"] = "tab"
                nav["detail_handle"] = extra_handles[-1]
                wait_for_detail_page(driver, timeout=cfg.PAGE_TIMEOUT_S)
                return nav
            time.sleep(0.5)

    switch_to_context_with(driver, RESULT_ROW_LOCATORS + TITLE_LINK_LOCATORS)
    title_element = None
    rows = find_elements_first_available(driver, RESULT_ROW_LOCATORS)
    row_index = int(summary.get("row_index", 0))

    if rows and row_index < len(rows):
        title_element = find_first(rows[row_index], ROW_TITLE_LOCATORS)
    else:
        links = find_elements_first_available(driver, TITLE_LINK_LOCATORS)
        if row_index < len(links):
            title_element = links[row_index]

    if title_element is None:
        raise RuntimeError(f"无法重新定位结果项: {summary.get('title')}")

    before_handles = set(driver.window_handles)
    before_url = clean_text(driver.current_url)
    if not safe_click(driver, title_element):
        raise RuntimeError(f"无法打开详情页: {summary.get('title')}")

    end_at = time.time() + 12
    while time.time() < end_at:
        extra_handles = [handle for handle in driver.window_handles if handle not in before_handles]
        if extra_handles:
            driver.switch_to.window(extra_handles[-1])
            nav["mode"] = "tab"
            nav["detail_handle"] = extra_handles[-1]
            wait_for_detail_page(driver, timeout=cfg.PAGE_TIMEOUT_S)
            return nav

        current_url = clean_text(driver.current_url)
        if current_url and current_url != before_url:
            nav["mode"] = "same_tab"
            wait_for_detail_page(driver, timeout=cfg.PAGE_TIMEOUT_S)
            return nav

        if switch_to_context_with(driver, DETAIL_TITLE_LOCATORS + DETAIL_ABSTRACT_LOCATORS):
            nav["mode"] = "same_tab"
            return nav

        time.sleep(0.5)

    raise RuntimeError(f"打开详情页超时: {summary.get('title')}")


def close_detail_page(driver: webdriver.Chrome, nav: dict[str, Any]) -> None:
    results_handle = nav.get("results_handle")
    mode = nav.get("mode")

    if mode == "tab":
        current_handle = driver.current_window_handle
        if current_handle != results_handle:
            try:
                driver.close()
            except Exception:
                pass
        try:
            driver.switch_to.window(results_handle)
        except Exception:
            pass
    else:
        try:
            driver.back()
        except Exception:
            pass

    wait_for_results_page(driver, timeout=cfg.PAGE_TIMEOUT_S)


def extract_detail_metadata(driver: webdriver.Chrome, summary: dict[str, Any]) -> dict[str, Any]:
    wait_for_detail_page(driver, timeout=cfg.PAGE_TIMEOUT_S)
    switch_to_context_with(driver, DETAIL_TITLE_LOCATORS + DETAIL_ABSTRACT_LOCATORS)

    title = element_text(find_first(driver, DETAIL_TITLE_LOCATORS)) or summary.get("title", "")
    abstract = clean_abstract(element_text(find_first(driver, DETAIL_ABSTRACT_LOCATORS)))
    authors = unique_join(texts_from_locators(driver, DETAIL_AUTHOR_LOCATORS)) or summary.get("authors", "")
    keywords = unique_join(texts_from_locators(driver, DETAIL_KEYWORD_LOCATORS), sep="; ")

    body_text = ""
    try:
        body_text = clean_text(driver.find_element(By.TAG_NAME, "body").text)
    except Exception:
        pass

    if not abstract:
        abstract = clean_abstract(extract_label_value(body_text, "摘要"))
    if not keywords:
        keywords = extract_label_value(body_text, "关键词")

    venue_header = element_text(find_first(driver, [(By.CSS_SELECTOR, ".doc-top .top-tip")]))
    venue_info = parse_cnki_venue_header(venue_header)
    source = summary.get("source", "") or venue_info.get("source") or extract_label_value(body_text, "来源")
    pub_date = summary.get("pub_date", "") or extract_label_value(body_text, "发表时间")
    year = extract_year(pub_date) or venue_info.get("year") or extract_year(body_text)
    doi = extract_doi(body_text)
    detail_url = clean_text(driver.current_url) or summary.get("detail_url", "")
    paper_id = summary.get("paper_id", "") or paper_id_from_url(detail_url)

    return {
        "title": title,
        "authors": authors,
        "source": source,
        "pub_date": pub_date,
        "year": year,
        "venue_header": venue_info.get("venue_header", ""),
        "volume": venue_info.get("volume", ""),
        "issue": venue_info.get("issue", ""),
        "pages": venue_info.get("pages", ""),
        "database": summary.get("database", ""),
        "abstract": abstract,
        "keywords": keywords,
        "doi": doi,
        "detail_url": detail_url,
        "paper_id": paper_id,
    }


def goto_next_page(driver: webdriver.Chrome, previous_first_title: str) -> bool:
    switch_to_context_with(driver, RESULT_ROW_LOCATORS + TITLE_LINK_LOCATORS)

    for locator in NEXT_PAGE_LOCATORS:
        button = find_first(driver, [locator])
        if button is not None and safe_click(driver, button):
            time.sleep(cfg.SLEEP_S)
            if wait_for_results_page(driver, timeout=cfg.PAGE_TIMEOUT_S):
                new_rows = collect_result_rows(driver, page_no=0)
                if new_rows:
                    new_title = clean_text(new_rows[0].get("title", ""))
                    if new_title and new_title != previous_first_title:
                        return True

    try:
        driver.switch_to.default_content()
        body = driver.find_element(By.TAG_NAME, "body")
        body.send_keys(Keys.RIGHT)
        time.sleep(cfg.SLEEP_S)
        if wait_for_results_page(driver, timeout=cfg.PAGE_TIMEOUT_S):
            new_rows = collect_result_rows(driver, page_no=0)
            if new_rows:
                new_title = clean_text(new_rows[0].get("title", ""))
                if new_title and new_title != previous_first_title:
                    return True
    except Exception:
        pass

    return False


def try_auto_search(driver: webdriver.Chrome, query: str) -> bool:
    if cfg.MANUAL_SEARCH_ONLY:
        return False

    flows = [auto_search_from_home, auto_search_from_advanced]
    for flow in flows:
        try:
            if flow(driver, query):
                return True
        except Exception as exc:
            print(f"⚠️ 自动检索步骤失败：{flow.__name__} -> {exc}")
    return False


def auto_search_from_home(driver: webdriver.Chrome, query: str) -> bool:
    safe_get(driver, get_home_url(), label="CNKI 首页")
    time.sleep(3)

    input_locators = [
        (By.ID, "txt_SearchText"),
        (By.CSS_SELECTOR, "#txt_SearchText"),
        (By.CSS_SELECTOR, "input.search-input"),
        (By.XPATH, "//input[contains(@placeholder,'检索')]"),
        (By.XPATH, "//input[contains(@placeholder,'搜索')]"),
    ]
    button_locators = [
        (By.ID, "btnSearch"),
        (By.CSS_SELECTOR, ".btn-search"),
        (By.XPATH, "//input[contains(@value,'检索')]"),
        (By.XPATH, "//button[contains(.,'检索')]"),
        (By.XPATH, "//button[contains(.,'搜索')]"),
    ]

    search_input = find_first(driver, input_locators)
    if search_input is None:
        return False

    search_input.clear()
    search_input.send_keys(query)

    button = find_first(driver, button_locators)
    if button is not None:
        safe_click(driver, button)
    else:
        search_input.send_keys(Keys.ENTER)

    return wait_for_results_page(driver, timeout=cfg.PAGE_TIMEOUT_S)


def auto_search_from_advanced(driver: webdriver.Chrome, query: str) -> bool:
    safe_get(driver, cfg.ADV_SEARCH_URL, label="CNKI 高级检索页")
    time.sleep(3)

    classify_button = find_first(
        driver,
        [
            (By.XPATH, "//ul[contains(@class,'search-classify-menu')]/li[4]"),
            (By.XPATH, "//*[@id='highSearch']"),
        ],
    )
    if classify_button is not None:
        safe_click(driver, classify_button)
        time.sleep(1)

    textarea = find_first(
        driver,
        [
            (By.XPATH, "//textarea[contains(@class,'textarea-major')]"),
            (By.XPATH, "//textarea[contains(@class,'ac_input')]"),
            (By.XPATH, "//textarea"),
        ],
    )
    if textarea is None:
        return False

    textarea.clear()
    textarea.send_keys(query)

    button = find_first(
        driver,
        [
            (By.XPATH, "//input[contains(@class,'btn-search')]"),
            (By.XPATH, "//button[contains(.,'检索')]"),
            (By.XPATH, "//input[contains(@value,'检索')]"),
        ],
    )
    if button is not None:
        safe_click(driver, button)
    else:
        textarea.send_keys(Keys.ENTER)

    return wait_for_results_page(driver, timeout=cfg.PAGE_TIMEOUT_S)


def write_metadata_csv(rows: list[dict[str, Any]], csv_path: Path | None = None) -> None:
    csv_path = csv_path or cfg.META_CSV
    fieldnames: list[str] = []
    for row in rows:
        for key in row.keys():
            if key not in fieldnames:
                fieldnames.append(key)

    if not fieldnames:
        fieldnames = DEFAULT_METADATA_FIELDS

    csv_path.parent.mkdir(parents=True, exist_ok=True)
    with open(csv_path, "w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def read_metadata_csv(csv_path: Path | None = None) -> list[dict[str, Any]]:
    csv_path = csv_path or cfg.META_CSV
    with open(csv_path, "r", encoding="utf-8-sig", newline="") as handle:
        return [dict(row) for row in csv.DictReader(handle)]


def save_metadata(rows: list[dict[str, Any]], params: dict[str, Any]) -> None:
    write_metadata_csv(rows)

    with open(cfg.PARAMS_JSON, "w", encoding="utf-8") as handle:
        json.dump(params, handle, ensure_ascii=False, indent=2)

    print("✅ saved:", cfg.META_CSV)
    print("✅ saved:", cfg.PARAMS_JSON)


def candidate_csv_path() -> Path:
    return getattr(cfg, "CANDIDATE_CSV", cfg.META_CSV.with_name("cnki_candidates.csv"))


def save_candidates(rows: list[dict[str, Any]]) -> None:
    path = candidate_csv_path()
    write_metadata_csv(rows, path)
    print("✅ saved candidates:", path)


def print_candidate_preview(rows: list[dict[str, Any]], limit: int = 20) -> None:
    if not rows:
        print("⚠️ 候选池为空，没有可预览的论文。")
        return

    print("\n" + "=" * 80)
    print(f"排序后候选池预览：前 {min(limit, len(rows))} / {len(rows)} 篇")
    print("=" * 80)
    for index, row in enumerate(rows[:limit], start=1):
        title = clean_text(row.get("title"))
        source = clean_text(row.get("source"))
        year = clean_text(row.get("year") or extract_year(row.get("pub_date", "")))
        cited = clean_text(row.get("cited_count"))
        downloads = clean_text(row.get("download_count"))
        print(f"{index:>3}. 被引={cited:<5} 下载={downloads:<5} 年={year:<4} | {title[:80]} | {source}")


def prompt_candidate_count(total_results: int | None, total_pages: int | None) -> int:
    default_n = int(getattr(cfg, "DEFAULT_CANDIDATE_N", None) or cfg.MAX_ITEMS)
    if total_results is not None:
        default_n = min(default_n, total_results)

    if not getattr(cfg, "INTERACTIVE_CANDIDATE_COUNT", True):
        return max(0, default_n)

    print("\n" + "=" * 80)
    print("候选池数量选择")
    print("=" * 80)
    print(f"CNKI 结果总数: {total_results if total_results is not None else '未识别'}")
    print(f"CNKI 结果总页数: {total_pages if total_pages is not None else '未识别'}")
    print(f"当前每页约 {cfg.ROWS_PER_PAGE} 条，config 默认候选上限 MAX_ITEMS={cfg.MAX_ITEMS}")
    print("如果你输入的数量大于默认 MAX_ITEMS，脚本会按你的输入自动翻更多页。")
    print("这一步只决定本次要从结果页收集多少条候选；收集后会排序预览，再问你下载多少篇 PDF。")
    print("=" * 80)

    max_hint = f"0-{total_results}" if total_results is not None else ">=0"
    while True:
        raw = input(f">>> 请输入本次要收集的候选数量（{max_hint}，回车={default_n}）：").strip()
        if not raw:
            return default_n
        try:
            n = int(raw)
        except ValueError:
            print("请输入整数，例如 200。")
            continue
        if n < 0:
            print("不能小于 0。")
            continue
        if total_results is not None and n > total_results:
            print(f"不能超过 CNKI 结果总数 {total_results}。")
            continue
        return n


def prompt_download_count(total_candidates: int, default_n: int | None = None) -> int:
    if total_candidates <= 0:
        return 0

    if not getattr(cfg, "INTERACTIVE_SELECT_TOP_N", True):
        if default_n is None:
            return total_candidates
        return max(0, min(int(default_n), total_candidates))

    default_label = f"{default_n}" if default_n is not None else f"全部候选 {total_candidates}"
    print("\n" + "=" * 80)
    print("下载数量选择")
    print("=" * 80)
    print(f"本次排序后的候选池共有 {total_candidates} 篇。")
    print("这是已经按你前面输入数量收集并排序后的候选池。")
    print("输入 0 表示只保存候选和最终 CSV，不下载 PDF。")
    print("=" * 80)

    while True:
        raw = input(f">>> 请输入要下载排序前多少篇（0-{total_candidates}，回车={default_label}）：").strip()
        if not raw:
            n = default_n if default_n is not None else total_candidates
        else:
            try:
                n = int(raw)
            except ValueError:
                print("请输入整数，例如 30。")
                continue

        if n < 0:
            print("不能小于 0。")
            continue
        if n > total_candidates:
            print(f"本次候选池只有 {total_candidates} 篇，请输入不超过这个数量。")
            continue
        return n


def download_from_order_url(
    driver: webdriver.Chrome,
    order_url: str,
    paper_id: str,
    title: str,
) -> tuple[str, str]:
    if not order_url:
        return "", "missing_order_url"

    before = download_snapshot()
    try:
        driver.get(order_url)
    except Exception:
        pass

    downloaded = wait_for_new_download(before, cfg.DOWNLOAD_WAIT_S)
    if downloaded is None:
        return "", "order_url_download_timeout"

    renamed = rename_downloaded_file(downloaded, paper_id=paper_id, title=title)
    if renamed.suffix.lower() == ".pdf":
        return str(renamed), "downloaded_via_order_url"
    suffix = renamed.suffix.lower()
    renamed.unlink(missing_ok=True)
    return "", f"rejected_non_pdf:{suffix}"


def download_pdfs_from_csv(driver: webdriver.Chrome, csv_path: Path | None = None) -> None:
    csv_path = csv_path or cfg.META_CSV
    rows = read_metadata_csv(csv_path)
    if not rows:
        raise RuntimeError(f"元数据 CSV 为空: {csv_path}")

    ok = 0
    skipped = 0
    failed = 0

    for index, row in enumerate(rows, start=1):
        title = clean_text(row.get("title"))
        paper_id = clean_text(row.get("paper_id"))
        detail_url = clean_text(row.get("detail_url") or row.get("document_url"))
        order_url = clean_text(row.get("pdf_order_url"))
        existing = find_existing_pdf(paper_id, title, clean_text(row.get("pdf_file")))

        print(f"\n[{index}/{len(rows)}] {title or '(无标题)'}")
        if existing is not None:
            row["pdf_file"] = str(existing)
            row["download_status"] = "skip_existing"
            skipped += 1
            print("  已存在，跳过:", existing.name)
            write_metadata_csv(rows, csv_path)
            continue

        if not detail_url:
            row["download_status"] = "error: missing_detail_url"
            failed += 1
            print("  失败: CSV 中没有详情页 URL")
            write_metadata_csv(rows, csv_path)
            continue

        try:
            driver.get(detail_url)
            if not wait_for_detail_page(driver, timeout=cfg.PAGE_TIMEOUT_S):
                raise RuntimeError("没有识别到详情页")

            detail_data = extract_detail_metadata(driver, row)
            resolved_title = clean_text(detail_data.get("title")) or title
            resolved_paper_id = clean_text(detail_data.get("paper_id")) or paper_id
            pdf_path, status = download_pdf_for_current_page(
                driver=driver,
                paper_id=resolved_paper_id,
                title=resolved_title,
            )
            if not pdf_path and order_url:
                driver.get(detail_url)
                wait_for_detail_page(driver, timeout=cfg.PAGE_TIMEOUT_S)
                pdf_path, status = download_from_order_url(
                    driver=driver,
                    order_url=order_url,
                    paper_id=resolved_paper_id,
                    title=resolved_title,
                )

            for key, value in detail_data.items():
                if value:
                    row[key] = value
            row["pdf_file"] = pdf_path
            row["download_status"] = status

            if pdf_path:
                ok += 1
                print("  完成:", Path(pdf_path).name)
            else:
                failed += 1
                print("  未下载:", status)
        except Exception as exc:
            failed += 1
            row["download_status"] = f"error: {exc}"
            print("  失败:", exc)
        finally:
            write_metadata_csv(rows, csv_path)

    print("\n" + "=" * 80)
    print(f"续下完成：新下载 {ok} 篇，已存在跳过 {skipped} 篇，失败 {failed} 篇")
    print("元数据已更新:", csv_path)
    print("=" * 80)


def main() -> None:
    ensure_dirs()
    print_environment_info()

    params = {
        "search_text": cfg.SEARCH_TEXT,
        "max_items": cfg.MAX_ITEMS,
        "max_pages": cfg.MAX_PAGES,
        "start_page": cfg.START_PAGE,
        "start_year": cfg.START_YEAR,
        "end_year": cfg.END_YEAR,
        "download_pdfs": cfg.DOWNLOAD_PDFS,
        "prefer_pdf_only": cfg.PREFER_PDF_ONLY,
        "scholarly_only": cfg.SCHOLARLY_ONLY,
        "pku_core_only": cfg.PKU_CORE_ONLY,
        "sort_by_citation": cfg.SORT_BY_CITATION,
        "interactive_candidate_count": cfg.INTERACTIVE_CANDIDATE_COUNT,
        "default_candidate_n": cfg.DEFAULT_CANDIDATE_N,
        "interactive_select_top_n": cfg.INTERACTIVE_SELECT_TOP_N,
        "default_download_n": cfg.DEFAULT_DOWNLOAD_N,
        "cnki_network_mode": getattr(cfg, "CNKI_NETWORK_MODE", "auto"),
    }

    print("\n" + "=" * 80)
    print("CONFIG PREVIEW")
    print("=" * 80)
    for key, value in params.items():
        print(f"{key:<18}= {value}")
    print("BASE_DIR           =", cfg.BASE_DIR)
    print("PDF_DIR            =", cfg.PDF_DIR)
    print("CANDIDATE_CSV      =", candidate_csv_path())
    print("META_CSV           =", cfg.META_CSV)
    print("=" * 80)

    driver = None
    temp_profile_dir = None
    rows: list[dict[str, Any]] = []
    seen_keys: set[str] = set()

    try:
        driver, temp_profile_dir = start_driver()
        safe_get(driver, get_home_url(), label="CNKI 入口页")
        time.sleep(2)

        prompt_user(
            "请先在当前 Chrome 中完成 CNKI 登录。\n"
            f"检索词默认是：{cfg.SEARCH_TEXT}\n"
            "脚本会先尝试自动检索；如果失败，你也可以手动搜完并停留在结果页。"
        )

        auto_ok = try_auto_search(driver, cfg.SEARCH_TEXT)
        if not auto_ok:
            prompt_user(
                "自动检索未识别成功。\n"
                f"请在当前浏览器中手动完成：登录 -> 搜索“{cfg.SEARCH_TEXT}” -> 停留在结果页。"
            )

        if not wait_for_results_page(driver, timeout=cfg.PAGE_TIMEOUT_S):
            raise RuntimeError("没有识别到 CNKI 结果页，请确认已完成登录和搜索。")

        apply_result_preferences(driver)

        total_results = parse_total_results(driver)
        if total_results is not None:
            print(f"✅ 识别到 CNKI 结果总数约为: {total_results} 条")
        else:
            print("⚠️ 没解析到结果总数。")
        params["total_results"] = total_results

        total_pages = parse_total_pages(driver)
        if total_pages is not None:
            print(f"✅ 识别到结果页总页数约为: {total_pages}")
        else:
            print("⚠️ 没解析到总页数，将按你输入的候选数量尝试翻页。")

        target_items = prompt_candidate_count(total_results, total_pages)
        params["requested_candidate_n"] = target_items

        if target_items <= 0:
            print("本次选择收集 0 条候选，结束检索，不进入下载。")
            save_candidates([])
            save_metadata([], params)
            return

        target_pages = math.ceil(target_items / max(cfg.ROWS_PER_PAGE, 1))
        if total_pages is not None:
            target_pages = min(target_pages, total_pages)

        current_page = cfg.START_PAGE
        traversed_pages = 0

        while traversed_pages < target_pages and len(rows) < target_items:
            page_rows = collect_result_rows(driver, current_page)
            if not page_rows:
                print(f"⚠️ 第 {current_page} 页未抓到结果，提前结束。")
                break

            print(f"\n📄 第 {current_page} 页识别到 {len(page_rows)} 条结果")
            first_title = clean_text(page_rows[0].get("title", ""))

            for summary in page_rows:
                if len(rows) >= target_items:
                    break

                dedupe_key = clean_text(summary.get("detail_url") or summary.get("title"))
                if dedupe_key in seen_keys:
                    continue
                seen_keys.add(dedupe_key)

                rows.append(
                    {
                        "page_no": summary.get("page_no", current_page),
                        "paper_id": summary.get("paper_id", ""),
                        "title": summary.get("title", ""),
                        "authors": summary.get("authors", ""),
                        "source": summary.get("source", ""),
                        "pub_date": summary.get("pub_date", ""),
                        "year": extract_year(summary.get("pub_date", "")),
                        "database": summary.get("database", ""),
                        "cited_count": summary.get("cited_count", 0),
                        "download_count": summary.get("download_count", 0),
                        "abstract": "",
                        "keywords": "",
                        "doi": "",
                        "detail_url": summary.get("detail_url", ""),
                        "pdf_order_url": summary.get("pdf_order_url", ""),
                        "pdf_file": "",
                        "download_status": "not_attempted",
                    }
                )
                print(f"  -> 已收集: {summary.get('title')}")

            # 搜索结果按页保存到候选池 CSV；最终选择后再写入 metadata CSV。
            save_candidates(rows)

            traversed_pages += 1
            if len(rows) >= target_items or traversed_pages >= target_pages:
                break

            if not goto_next_page(driver, first_title):
                print("⚠️ 无法翻到下一页，结束抓取。")
                break

            current_page += 1
            time.sleep(cfg.SLEEP_S)

        print("\n✅ 搜索结果收集结束")
        if cfg.SORT_BY_CITATION:
            rows.sort(key=lambda row: int(row.get("cited_count") or 0), reverse=True)
        if len(rows) < cfg.MIN_ITEMS_WARN:
            print(f"⚠️ 只收集到 {len(rows)} 条，低于提醒阈值 {cfg.MIN_ITEMS_WARN} 条。")
        save_candidates(rows)
        print_candidate_preview(rows, limit=20)

        selected_n = prompt_download_count(len(rows), cfg.DEFAULT_DOWNLOAD_N)
        selected_rows = rows[:selected_n]
        params["collected_candidates"] = len(rows)
        params["selected_download_n"] = selected_n

        print(f"共选择 {len(selected_rows)} 条记录写入 metadata，接下来从 metadata CSV 下载 PDF。")
        save_metadata(selected_rows, params)
        if cfg.DOWNLOAD_PDFS and selected_rows:
            download_pdfs_from_csv(driver, cfg.META_CSV)
        elif selected_n == 0:
            print("已选择 0 篇：只保存候选 CSV 和空的最终 metadata，不下载 PDF。")

    finally:
        if driver is not None:
            try:
                driver.quit()
            except Exception:
                pass

        if temp_profile_dir is not None and temp_profile_dir.exists():
            try:
                shutil.rmtree(temp_profile_dir, ignore_errors=True)
                print(f"🧹 已删除临时 profile: {temp_profile_dir}")
            except Exception as exc:
                print(f"⚠️ 删除临时 profile 失败: {temp_profile_dir}, error={exc}")


if __name__ == "__main__":
    main()
