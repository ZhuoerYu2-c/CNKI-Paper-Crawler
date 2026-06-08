from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent


@dataclass
class Config:
    # =========================
    # 1) 检索配置
    # =========================
    SEARCH_TEXT: str = "水下机器人"
    # MAX_ITEMS/MAX_PAGES 是候选池默认上限。脚本看到总结果数后会先问你本次实际收集多少条候选。
    MAX_ITEMS: int = 100
    MAX_PAGES: int = 5
    ROWS_PER_PAGE: int = 20
    START_PAGE: int = 1
    # 年份不限制就填 None；例如 2020-2026 就写 START_YEAR=2020, END_YEAR=2026。
    START_YEAR: int | None = 2020
    END_YEAR: int | None = 2026
    SCHOLARLY_ONLY: bool = True
    PKU_CORE_ONLY: bool = True
    SORT_BY_CITATION: bool = True
    MIN_ITEMS_WARN: int = 10
    INTERACTIVE_CANDIDATE_COUNT: bool = True
    DEFAULT_CANDIDATE_N: int | None = None
    INTERACTIVE_SELECT_TOP_N: bool = True
    DEFAULT_DOWNLOAD_N: int | None = None

    # =========================
    # 2) 运行节奏
    # =========================
    SLEEP_S: float = 1.2
    PAGE_TIMEOUT_S: int = 30
    PAGE_LOAD_STRATEGY: str = "eager"
    DOWNLOAD_WAIT_S: int = 120

    # =========================
    # 3) 浏览器配置
    # =========================
    HEADLESS: bool = False
    MANUAL_SEARCH_ONLY: bool = False
    USE_TEMP_PROFILE: bool = False
    # 只影响脚本启动的 Chrome 进程，不修改系统 VPN。
    DISABLE_PROXY: bool = True
    CLEAR_PROXY_ENV: bool = True
    CHROME_BINARY: Path = Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
    CHROMEDRIVER_PATH: Path | None = None
    PROFILE_DIR: Path = (PROJECT_ROOT / "cnki_profile").resolve()
    TEMP_PROFILE_PARENT: Path = (PROJECT_ROOT / "tmp_profiles").resolve()

    # VPN 开启时，系统 DNS 可能把 CNKI 解析到海外入口并返回 HTTP 418。
    # 这里只给脚本启动的 Chrome 注入校园网 DNS 解析结果，不修改系统 DNS/VPN。
    # auto: 能拿到校园网 DNS 映射就走国内 CNKI；拿不到就走海外/校外入口。
    # campus: 强制走 www.cnki.net 国内入口；offcampus: 强制走 oversea.cnki.net。
    CNKI_NETWORK_MODE: str = "auto"
    USE_CAMPUS_DNS_FOR_CNKI: bool = True
    CAMPUS_DNS_SERVER: str = "202.120.190.108"
    CNKI_DIRECT_HOSTS: tuple[str, ...] = (
        "www.cnki.net",
        "kns.cnki.net",
        "kns8.cnki.net",
        "search.cnki.net",
        "login.cnki.net",
        "my.cnki.net",
        "bar.cnki.net",
        "docdown.cnki.net",
        "download.cnki.net",
        "piccache.cnki.net",
        "navi.cnki.net",
        "kreader.cnki.net",
        "epub.cnki.net",
        "mall.cnki.net",
    )

    # =========================
    # 4) 输出目录
    # =========================
    BASE_DIR: Path = (PROJECT_ROOT / "Paper_test").resolve()
    PDF_DIR: Path = (PROJECT_ROOT / "Paper_test/pdfs").resolve()
    CANDIDATE_CSV: Path = (PROJECT_ROOT / "Paper_test/cnki_candidates.csv").resolve()
    META_CSV: Path = (PROJECT_ROOT / "Paper_test/cnki_metadata.csv").resolve()
    PARAMS_JSON: Path = (PROJECT_ROOT / "Paper_test/cnki_query_params.json").resolve()

    # =========================
    # 5) 执行开关
    # =========================
    DOWNLOAD_PDFS: bool = True
    PREFER_PDF_ONLY: bool = True

    # =========================
    # 6) CNKI 页面入口
    # =========================
    HOME_URL: str = "https://www.cnki.net/"
    OFFCAMPUS_HOME_URL: str = "https://oversea.cnki.net/index/"
    SEARCH_URL: str = "https://kns.cnki.net/kns8s/defaultresult/index"
    ADV_SEARCH_URL: str = (
        "https://kns.cnki.net/kns8/AdvSearch?"
        "dbprefix=SCDB&&crossDbcodes=CJFQ%2CCDMD%2CCIPD%2CCCND%2CCISD%2CSNAD%2CBDZK%2CCJFN%2CCCJD"
    )


cfg = Config()
