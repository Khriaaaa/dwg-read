---
name: dwg-read
version: 0.2.2
description: "目的：让任何 LLM 精准读 DWG 图纸——本地纯标准库解析器（头/段表/Handles/对象/文本/块）出结构化 JSON/Markdown；或 --oda 走 NAS dwg-svc（ODA+ezdxf）做完整高精度抽取与对照。口语：读 DWG、DWG 转 JSON、CAD 图纸解析、查图层文字块。"
triggers: DWG,DXF,AutoCAD,图纸,ezdxf,ODA,CAD
---

# dwg-read — 让模型读 DWG（本地解析 + ODA 高精度）

## 什么时候用
用户给 `.dwg` 或问图纸内容（版本、图层、文字、块/插入、实体计数）→ 用本技能。
**先跑 CLI 拿 JSON/Markdown 再按需查询，不要把 DWG 二进制直接喂模型。**

## 工具：`scripts/dwg_read.py`（纯 Python3 标准库，无第三方依赖）

```bash
D=~/.workbuddy/skills/dwg-read/scripts/dwg_read.py   # Windows: C:\Users\Administrator\.workbuddy\skills\dwg-read\scripts\dwg_read.py
# 原 Linux 路径: /var/minis/skills/dwg-read/scripts/dwg_read.py

python3 $D file.dwg                 # 默认：摘要 JSON（stdout）
python3 $D file.dwg --md            # LLM 友好 Markdown 摘要（推荐先读这个）
python3 $D file.dwg --json          # 全量 JSON（不截断）
python3 $D file.dwg --type TEXT --layer 0 --limit 20   # 按需查询 texts/inserts
python3 $D file.dwg --oda           # 高精度：调 NAS dwg-svc（ODA File Converter 27.11 + ezdxf）
python3 $D file.dwg --oda --compare # 本地 vs ODA 一致性对照（layers/texts/blocks/entity）
```

环境变量：`DWG_SVC_URL`（默认 `http://localhost:18877`）、`DWG_SVC_TOKEN`（dwg-svc 的 token，无默认值，需自行设置）。
支持 R2004+ 容器（AC1018..AC1032）；详细对象解码（TEXT/MTEXT/INSERT/LAYER/BLOCK_HEADER）在
AC1024+ 与 **AC1018 (R2004) 原生支持**；AC1021/AC1027 best-effort（未单独验证）。
- AC1018/R2004 路径：Classes 节行内 TV（BS 长度含 NUL，GBK 字符集）→ 对象头为 `BS type + u32-LE bitsize + handle`
  → handle 流起点 `data_start+bitsize` → LAYER/BLOCK_HEADER 名 `3bit + BS len + TV` → TEXT/MTEXT/INSERT 字段以 raw RD
  + 行内 TV 文本解码（2026-12-19 实测：曾家岩共青团旧改平面26.12.4_t3.dwg，1330 实体 / 35 层 / 144 TEXT / 205 INSERT，
  与 LibreDWG 全量一致；LAYOUT 名未解，回退由 `*Paper_Space*` 块派生 Layout1/Layout2）。

## 输出结构（JSON）
`{ok, source: local|oda, file{name,size,sha256}, version, header{...128B字段+appver/codepage/maintenance},
 layers[], entity_count{total,by_type,by_layer}, texts[{type,text,layer,space,insert,height,rotation,handle}],
 blocks[{name,insert_count}], layouts[], bbox(仅 --oda), inserts[], handles{count,crc_bad},
 object_count, warnings[]}`

## 精度/限制（实测 2026-12-18）
- 本地 vs ODA（sample_AC1032.dwg 1.08MB）：layers 19=19、texts 34=34（文本多重集一致）、blocks 23=23、
  layouts 4=4 全部一致；entity 169 vs 168，唯一差异 1 个 `SHAPE`（本地有、ODA DXF 无）。
- AecObjects.dwg：layers 7=7、blocks 4=4、layouts 2=2、entity 7=7；类型差异是 AEC_* 自定义类 vs ODA
  的 `ACAD_PROXY_ENTITY`（ODA 没装 AEC 模块所致，符合预期）。
- 本地解析不含几何坐标（只解文本/插入点）；bbox 要 `--oda`。
- 截断/损坏文件 → 输出 `{ok:false,error}`；不支持 AC1018 之前版本（报 unsupported）。
- ODA 不可达时 `--oda` 会 `{ok:false,error}`（不影响本地模式）。

## 日志 / 排查（v0.2.1 起默认开启）
每次跑 CLI 都往 JSON Lines 日志里写一行一个事件，**默认路径 `~/.dwg-read-logs/dwg_read.log`**，
stderr 最后一行会打印 `log: <path>` —— 让用户发排查信息时，把那个日志文件（或 `tail -n 50` 输出）发来即可。

- 开关/路径：`--log FILE`、`--log-dir DIR`（目录内 dwg_read.log）、环境变量 `DWG_READ_LOG`（=文件路径）、
  `--no-log` 关闭、`--debug` 加详细事件。优先级：`--no-log` > `--log` > `--log-dir` > `DWG_READ_LOG` > 默认。
- 轮转：文件 >5MB 时改名 `.1`（保留 1 个备份）。
- 记什么：ts/level/event/run_id/版本/python/os、脱敏后 cmdline（token 参数标 `<redacted>`）、
  输入文件 path/size/md5/mtime、DWG 版本、各阶段耗时与计数（header/page_map/section_map/handles/classes/
  objects、TEXT/MTEXT/INSERT/LAYOUT 计数、warnings）、`--oda` 的 URL(无 token)/状态/耗时/错误原文/fallback、
  异常 traceback、exit_code、total_ms。**不记文件内容，不记 --oda-token / X-Token。**
- 日志写失败不会影响主流程（stderr 提示一次后忽略）。
- 排查小贴士：看最后一条 `finish` 的 exit_code/total_ms；错误看 `error` 事件的 `traceback`；ODA 问题看
  `oda_request`→`oda_error` 的 status/body_preview；慢看各 `stage` 的 `ms`。

## 来源
2026-12-18 S36 对 AutoCAD 2025 acdb25.dll 的逆向规格（头/段表/Handles/Classes/对象头字段 +
`acdbReadDrawing` 调用链）实现，见 `/var/minis/shared/dwg-llm/autocad-deepdive.md`。

## 旧版 ODA/DXF 管线（仅供参考）
DWG→DXF：ODA File Converter（免费，Linux x64）或 LibreDWG dwg2dxf；DXF→ezdxf→JSON 摘要。
手机 arm64 跑不了 ODA x64 → 转换放 NAS（dwg-svc :18877，`POST /convert`，token 鉴权）。
