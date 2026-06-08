# CNKI Paper Crawler

一个用于检索、筛选、下载 CNKI 论文 PDF，并可衔接 MinerU 转换与 Markdown 汇总的 Python 爬虫工作流。

项目重点解决的是中文文献批量处理流程：从知网检索入口进入，按关键词、年份、核心期刊、学术期刊和被引排序收集候选论文，再选择前 N 篇下载 PDF。下载完成后，可以继续调用 MinerU 将 PDF 转为 Markdown，最后合并为一个总文档，方便后续阅读、整理和写作。

> 本仓库只包含脚本代码和运行说明，不包含任何账号信息、浏览器 Cookie、下载论文、转换结果或个人数据。请在遵守 CNKI 网站规则、版权要求和机构授权范围的前提下使用。

## 功能特点

- 使用 Selenium 控制 Chrome 打开 CNKI 页面
- 支持关键词、年份、北大核心、学术期刊和被引排序等筛选逻辑
- 自动读取搜索结果页中的标题、作者、来源、日期、摘要、关键词、DOI、被引量和下载量
- 支持交互式选择候选池数量和最终下载数量
- 下载结果保存为结构化 CSV，便于断点续下
- 支持使用已有 metadata CSV 继续补下载 PDF
- 支持接入 MinerU API，将 PDF 转换为 Markdown
- 支持把多篇 Markdown 合并为 `raw/total.md`
- 对浏览器 Profile、Token、PDF、CSV 输出和转换结果做了 `.gitignore` 防护

## 项目结构

```text
.
├── cnki_pipeline.py      # CNKI 检索、筛选、元数据提取和 PDF 下载主流程
├── config_cnki.py        # 检索条件、浏览器、网络模式和输出路径配置
├── duandianxv.py         # 断点续下 PDF，不重新搜索
├── mineru_convert.py     # 调用 MinerU API，将 PDF 转换为 Markdown
├── totalmd.py            # 汇总 MinerU Markdown，生成 raw/total.md
├── run_all.py            # 串联下载、转换、汇总的一键流程
├── requirements.txt      # pip 依赖
├── environment.yml       # conda 环境配置
└── Paper_test/           # 运行时输出目录，仓库中只保留 .gitkeep
```

## 安装依赖

推荐使用 Python 3.10 或更高版本。

使用 pip：

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

或使用 conda：

```bash
conda env create -f environment.yml
conda activate cnki-crawler
```

## 配置检索条件

打开 `config_cnki.py`，重点修改下面几项：

```python
SEARCH_TEXT = "水下机器人"
MAX_ITEMS = 100
MAX_PAGES = 5
START_YEAR = 2020
END_YEAR = 2026
SCHOLARLY_ONLY = True
PKU_CORE_ONLY = True
SORT_BY_CITATION = True
```

说明：

- `SEARCH_TEXT`：检索关键词
- `MAX_ITEMS`：候选池最多收集多少条
- `MAX_PAGES`：最多翻多少页搜索结果
- `START_YEAR` / `END_YEAR`：年份范围；不限制时填 `None`
- `SCHOLARLY_ONLY`：是否筛选学术期刊
- `PKU_CORE_ONLY`：是否筛选北大核心
- `SORT_BY_CITATION`：是否按被引量排序

如果 Chrome 不在默认位置，修改：

```python
CHROME_BINARY = Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
```

Windows 或 Linux 用户需要改成自己的 Chrome 路径，或配置 `CHROMEDRIVER_PATH`。

## 搜索并下载 PDF

```bash
python cnki_pipeline.py
```

运行流程：

1. 脚本启动一个独立 Chrome。
2. 浏览器打开 CNKI 后，按提示完成登录或机构认证。
3. 回到终端按回车。
4. 脚本自动检索、筛选、排序和读取候选结果。
5. 终端会显示候选论文预览，并询问实际下载前多少篇。
6. 下载完成后，元数据保存在 `Paper_test/cnki_metadata.csv`，PDF 保存在 `Paper_test/pdfs/`。

如果 CNKI 页面结构变化导致自动搜索失败，脚本会提示你手动搜索并停留在结果页，然后继续读取结果。

## 断点续下

如果下载中断，不需要重新搜索。直接运行：

```bash
python duandianxv.py
```

该脚本会读取已有的 `Paper_test/cnki_metadata.csv`，跳过已经完整存在的 PDF，只补下载缺失项。

## MinerU 转 Markdown

如果需要把下载好的 PDF 转为 Markdown，先设置 MinerU Token：

```bash
export MINERU_TOKEN="your_token_here"
```

也可以在项目根目录创建本地文件 `token.txt`，但该文件已被 `.gitignore` 忽略，不能提交到公开仓库。

然后运行：

```bash
python mineru_convert.py
```

转换结果会保存到：

```text
Paper_test/mineru_out/
```

需要指定转换范围时，修改 `mineru_convert.py` 顶部：

```python
START_N = 5
END_N = 20
```

`START_N = None`、`END_N = None` 表示自动转换全部 PDF。

## 汇总 Markdown

```bash
python totalmd.py
```

脚本会读取 `Paper_test/mineru_out/` 中的 Markdown，复制到 `raw/001.md`、`raw/002.md` 等文件，并生成：

```text
raw/total.md
```

默认会在每篇 Markdown 前加入从 CNKI 元数据识别到的标题、作者、来源、日期、DOI、关键词和详情页 URL。

如果不想添加元数据：

```bash
python totalmd.py --no-metadata
```

## 一键流程

```bash
python run_all.py
```

该脚本会串联：

1. CNKI 检索与 PDF 下载
2. 下载完整性检查
3. MinerU 转换
4. Markdown 汇总

如果希望 `run_all.py` 自动进入某个 conda 环境，可以设置：

```bash
export CNKI_CONDA_ENV="cnki-crawler"
```

不设置时，脚本会直接使用当前 Python 环境。

## 网络模式

`config_cnki.py` 中的 `CNKI_NETWORK_MODE` 支持三种模式：

```python
CNKI_NETWORK_MODE = "auto"
```

- `auto`：优先尝试国内入口，失败时使用校外入口
- `campus`：强制使用国内 CNKI 入口
- `offcampus`：强制使用校外入口

该逻辑只影响脚本启动的 Chrome，不会修改系统 DNS、系统代理或 VPN 设置。

## 不会提交的文件

公开仓库中不会包含下面内容：

- `cnki_profile/`：Chrome 登录资料、Cookie、历史记录
- `tmp_profiles/`：临时浏览器 Profile
- `Paper_test/*.csv`、`Paper_test/*.json`：检索结果、下载元数据和运行参数
- `Paper_test/pdfs/`：下载的论文 PDF
- `Paper_test/mineru_out/`：MinerU 转换结果
- `raw/`：合并后的 Markdown 输出
- `token.txt`、`.env`：本地 Token 或环境变量文件
- `__pycache__/`、`*.pyc`：Python 缓存

## 合规提醒

该项目是自动化脚本示例。使用时需要确保：

- 你拥有访问和下载相关论文的合法权限
- 不绕过网站安全机制或访问控制
- 不批量传播受版权保护的 PDF 文件
- 控制访问频率，避免给目标网站造成压力
- 不把 Cookie、账号、Token 或下载内容提交到公开仓库

## License

MIT
