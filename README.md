# dwg-read

让任何 LLM 精准读 DWG 图纸。本地纯标准库解析器（头 / 段表 / Handles / 对象 / 文本 / 块）输出结构化 JSON / Markdown；可选 `--oda` 对接任意自建高精度转换服务（ODA + ezdxf）做完整抽取与对照。

不要把 DWG 二进制直接喂模型，先跑 CLI 拿 JSON / Markdown 再按需查询。

## 快速开始

无第三方依赖，Python 3 标准库即可。

```bash
git clone https://github.com/Khriaaaa/dwg-read.git
D=dwg-read/scripts/dwg_read.py

python3 $D file.dwg                 # 默认：摘要 JSON（stdout）
python3 $D file.dwg --md            # LLM 友好 Markdown 摘要（推荐先读这个）
python3 $D file.dwg --json          # 全量 JSON（不截断）
python3 $D file.dwg --type TEXT --layer 0 --limit 20   # 按需查询 texts/inserts
```

## 高精度模式（--oda）

本仓库不带任何默认服务地址或内置 token。要用 `--oda` 请自建转换服务并显式传入地址：

```bash
python3 $D file.dwg --oda --oda-url http://HOST:PORT            # 高精度抽取
python3 $D file.dwg --oda --oda-url http://HOST:PORT --compare  # 本地 vs 服务端对照
```

环境变量：`DWG_SVC_URL`（`--oda` 时必填，无默认值）、`DWG_SVC_TOKEN`（可选，以 `X-Token` 头发送；为空则不发）。

服务接口约定：

- `POST {url}/convert`，`multipart/form-data`，字段名 `file`；可选请求头 `X-Token: <token>`
- 返回 JSON：`{ok, meta{acadver,...}, layers[], texts[], inserts[], blocks[], layouts[], entity_count{total,by_type}, bbox, warnings[]}`
- 参考实现：ODA File Converter（免费）+ Python `ezdxf`；也可用 LibreDWG `dwg2dxf` + `ezdxf` 搭同接口

## 支持范围

- R2004+ 容器（AC1018..AC1032）；详细对象解码（TEXT / MTEXT / INSERT / LAYER / BLOCK_HEADER）在 AC1024+ 与 AC1018（R2004）原生支持；AC1021 / AC1027 best-effort（未单独验证）
- AC1018 / R2004 路径实测：平面图样本 1330 实体 / 35 层 / 144 TEXT / 205 INSERT，与 LibreDWG 全量一致
- 本地解析不含几何坐标（只解文本 / 插入点）；bbox 需要 `--oda`
- 截断 / 损坏文件输出 `{ok:false,error}`；不支持 AC1018 之前版本（报 unsupported）

## 输出结构（JSON）

```
{ok, source: local|oda, file{name,size,sha256}, version,
 header{...}, layers[], entity_count{total,by_type,by_layer},
 texts[{type,text,layer,space,insert,height,rotation,handle}],
 blocks[{name,insert_count}], layouts[], bbox(仅 --oda), inserts[],
 handles{count,crc_bad}, object_count, warnings[]}
```

## 精度（实测）

- 本地 vs ODA（sample_AC1032.dwg 1.08MB）：layers 19=19、texts 34=34、blocks 23=23、layouts 4=4 全部一致；entity 169 vs 168，唯一差异 1 个 `SHAPE`
- AecObjects.dwg：layers / blocks / layouts / entity 全部一致；类型差异是 AEC_* 自定义类 vs ODA 的 `ACAD_PROXY_ENTITY`

## 日志 / 排查

每次运行往 JSON Lines 日志写事件，默认路径 `~/.dwg-read-logs/dwg_read.log`，stderr 最后一行打印 `log: <path>`。

- 开关 / 路径：`--log FILE`、`--log-dir DIR`、环境变量 `DWG_READ_LOG`、`--no-log` 关闭、`--debug` 加详细事件
- 不记文件内容，不记 `--oda-token` / `X-Token`
- 日志写失败不影响主流程

## 作为 Skill 使用

仓库根目录的 `SKILL.md` 是给 LLM agent 的技能说明（触发词：DWG、DXF、AutoCAD、图纸、ezdxf、ODA、CAD），把整个仓库放进 agent 的 skills 目录即可。

## 来源

基于 DWG 容器格式公开规格（OpenDesign spec v5.4.1）与对 AutoCAD 2025 `acdb25.dll` 的静态分析实现（头 / 段表 / Handles / Classes / 对象头字段 + `acdbReadDrawing` 调用链）。
