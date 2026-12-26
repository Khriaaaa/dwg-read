# dwg-read

**让任何 LLM 读懂 DWG 图纸——一个纯 Python 标准库脚本，不装 AutoCAD，零依赖，不联网。**

把 `.dwg` 交给 AI，它读不了：DWG 是二进制容器。`dwg-read` 只有一个文件（`scripts/dwg_read.py`，Python 3 标准库），
把图纸变成 LLM 能推理的结构化 JSON 或 Markdown：版本、图层、实体统计、带坐标的文字、块/插入点、布局、
handle 表健康度，发现问题时带 warnings。

- 单文件、零依赖，能跑 Python 3 的地方都能跑（Linux / macOS / Windows / 手机）
- 只读，本地，不改原图；不传 `--oda` 就绝不联网
- 为 AI 设计：`--md` 给紧凑的 Markdown 摘要，`--json` 给完整结构化 JSON
- 与 LibreDWG、ODA 做过实测对照（见「精度」）

**当前版本：1.2.0**（2026-12-25）—— 见 [CHANGELOG](./CHANGELOG.md)

## 快速开始

```bash
git clone https://github.com/Khriaaaa/dwg-read.git
cd dwg-read

python3 scripts/dwg_read.py drawing.dwg            # 摘要 JSON（stdout）
python3 scripts/dwg_read.py drawing.dwg --md       # Markdown 摘要，推荐给 LLM
python3 scripts/dwg_read.py drawing.dwg --json     # 全量 JSON
python3 scripts/dwg_read.py drawing.dwg --type TEXT --layer "A-WALL" --limit 20
```

### 安装（可选，一条命令）

```bash
./install.sh                 # 复制到 ~/.local/share/dwg-read，生成 ~/.local/bin/dwg-read 与 dwg-mcp
PREFIX=/custom/dir ./install.sh
dwg-read drawing.dwg --md
```

### 一句话让 AI 自己装

把这段发给你的 AI 助手（Codex / Claude Code / Cursor / WorkBuddy / ChatGPT 本地 agent…），并把 `.dwg` 路径给它：

```text
把 https://github.com/Khriaaaa/dwg-read clone 到 ./tools/dwg-read，然后运行
  python3 tools/dwg-read/scripts/dwg_read.py <DWG 路径> --md
再根据输出回答我关于这张图纸的问题。
如果失败，告诉我缺什么（python3 要在 PATH 里）。
```

## 能抽什么

```json
{
  "ok": true,
  "source": "local",
  "file": {"name": "…", "size": 722276, "sha256": "…"},
  "version": "AC1018",
  "header": {"codepage": 39, "appver": "0x21", "sections": 12},
  "layers": ["0", "土-墙体"],
  "entity_count": {"total": 1330, "by_type": {"LINE": 680, "INSERT": 205}, "by_layer": {"…": 0}},
  "texts": [{"type": "TEXT", "text": "M1219", "layer": "土-门窗编号", "space": "Model", "insert": [49659.0, 18021.9], "height": 180.0, "rotation": 0.0, "handle": "…"}],
  "blocks": [{"name": "…", "insert_count": 60}],
  "layouts": ["Layout1", "Layout2"],
  "inserts": [{"name": "…", "layer": "…", "insert": [0, 0]}],
  "handles": {"count": 10307, "crc_bad": 0},
  "object_count": 10307,
  "warnings": []
}
```

- `texts`：TEXT / MTEXT 的字符串、图层、空间、插入点、字高、旋转、handle
- `blocks` / `inserts`：块名、插入次数与插入点（数门窗、家具、阀门靠这个）
- `entity_count.by_type` / `by_layer`：所有解出的实体都计数

## CLI 选项

| 选项 | 作用 |
|---|---|
| `FILE.dwg` | 输入图纸 |
| `--md` | Markdown 摘要（给 LLM 读） |
| `--json` | 全量 JSON，不截断 |
| `--type TEXT,INSERT` | 按实体类型过滤 |
| `--layer NAME` | 按图层过滤 |
| `--limit N` | 限制返回条数 |
| `--oda --oda-url URL` | 可选：改用你自己的外部转换服务 |
| `--compare` | 配合 `--oda`：本地 vs ODA 结果对照 |
| `--log FILE`、`--log-dir DIR`、`--no-log`、`--debug` | 日志控制 |
| `-h` | 帮助 |

## 当 MCP 服务器用

`scripts/dwg_mcp.py` 是一个极小的 MCP（stdio）服务器（纯标准库），只暴露一个工具 `read_dwg`。

```json
{
  "mcpServers": {
    "dwg-read": {
      "command": "python3",
      "args": ["/path/to/dwg-read/scripts/dwg_mcp.py"]
    }
  }
}
```

`read_dwg(path, mode="md"|"json", type?, layer?, limit?)` 调 CLI 并把输出作为文本返回，任何 MCP stdio 客户端都能挂。

## 测试

```bash
python3 -m unittest discover -s tests -v
DWG_READ_TEST_DWG=/path/to/any.dwg python3 -m unittest discover -s tests -v   # 顺带测一张真图
```

## 精度

实测（本地解析 vs ODA/ezdxf + LibreDWG）：

- `sample_AC1032.dwg`（1.08 MB）：layers 19=19、texts 34=34、blocks 23=23、layouts 4=4；
  entity 169 vs 168，唯一差异 1 个 `SHAPE`（本地有、ODA DXF 导出没有）。
- `AecObjects.dwg`：layers 7=7、blocks 4=4、layouts 2=2、entity 7=7；类型差异是 AEC 自定义类 vs ODA 的
  `ACAD_PROXY_ENTITY`（ODA 没装 AEC 模块，符合预期）。
- 一张 R2004（AC1018）平面图 1330 实体 / 35 层 / 144 TEXT / 205 INSERT，与 LibreDWG 全量一致。

## 支持版本与限制

- R2004–R2018+ 容器：**AC1018 (R2004) 原生**，AC1024 (R2010)、AC1032 (R2018)；AC1021 / AC1027 尽力而为
- 早于 AC1018 的版本 → 报 `{ok:false,error}`
- 本地模式**不抽几何坐标**（只有文字、插入点、计数、图层）；要几何用 `--oda` 对接自己的转换服务
- 损坏/截断文件返回 `{ok:false,error}` 不崩
- `--oda` 没给 URL 或服务不可达 → `{ok:false,error}`，不影响本地模式

## 可选：`--oda` 外部转换服务接口

`--oda` 只是一个**接口**，不带任何默认服务、不带内置 token。

- `POST {url}/convert`，`multipart/form-data`，字段名 `file`；可选请求头 `X-Token: <token>`
- 返回 JSON：`{ok, meta{acadver,…}, layers[], texts[], inserts[], blocks[], layouts[], entity_count{total,by_type}, bbox, warnings[]}`
- 配置：`--oda-url` / `--oda-token` 或环境变量 `DWG_SVC_URL` / `DWG_SVC_TOKEN`
- 参考实现：ODA File Converter + Python `ezdxf`；或 LibreDWG `dwg2dxf` + `ezdxf`

```bash
python3 scripts/dwg_read.py drawing.dwg --oda --oda-url http://127.0.0.1:8080
DWG_SVC_URL=http://127.0.0.1:8080 python3 scripts/dwg_read.py drawing.dwg --oda --compare
```

## 日志

每次运行往 `~/.dwg-read-logs/dwg_read.log` 追加 JSON Lines 事件（stderr 会打印 `log: <path>`）：
版本、耗时、计数、脱敏后的命令行参数、错误——不记文件内容、不记 token。
可用 `--log` / `--log-dir` / `DWG_READ_LOG` 改路径，`--no-log` 关闭。

## 原理

按 DWG 容器格式（AutoCAD acdb25 / OpenDesign spec v5.4.1）解析：
128 字节头 → XOR-LCG 块 → page map → section map → Classes / Handles / AcDb 对象 → 逐对象字段。
详细解码（TEXT/MTEXT/INSERT/LAYER/BLOCK_HEADER/LAYOUT）覆盖 AC1018 与 AC1024+，其余实体只计数。

## 天正 T20 / AutoCAD 2024 研究包（1.2.0）

`research/t20/` 是并入的逆向成果包：AC1024–AC1032 纯标准库解析工具、49 个 TCH_* 自定义类对象解析器、TgDataEncrypt 编解码、原理与规格笔记和真实样本。样本上 TCH 全量校验 49/49 闭合。见 `research/t20/README.txt`。

样本实测：`TZ_native4.dwg` 读出 80 图层 / 150 实体 / 907 handles，TCH 校验 49/49 闭合。

## 仓库结构

```
scripts/dwg_read.py   主解析器（CLI）
scripts/dwg_mcp.py    MCP stdio 服务（read_dwg，带工具注解）
research/t20/         天正 T20 / AutoCAD 2024 逆向包
tests/                unittest（16 用例）
SKILL.md              Agent 技能说明
```

## 许可

MITNC-1.0（MIT + NO CLAUDE）—— 见 [`LICENSE`](./LICENSE)。
