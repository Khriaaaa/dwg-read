天正 T20 / AutoCAD 2024 DWG 解析逆向成果包  (2026-12-25)

目录说明
- tools/   AC1032 DWG 解析器 Python 源码（纯标准库）
  * r2004_reader.py          AC1024-AC1032 文件头解密 + 段表 + LZ77 解压
  * dwg_objects.py           对象映射表(句柄->偏移)
  * dwg_classes_objects.py   类表 / 对象公共头(含 EED 循环修正)
  * common_entity.py         实体公共头
  * dwg_std.py               标准/内置类字段解析（860/860 三流闭合；含 518/519 ViewStyle）
  * t20_*.py                 TCH_* 自定义类 49 个对象解析器（520-546）
  * t20_sweep_verify.py      TCH 全量闭合校验（49/49）
  * dwg_sections.py          非对象段解析（SummaryInfo/AppInfo/AuxHeader/Preview…）
  * t20enc.py                TgDataEncrypt 数值加密编解码（600 组往返自检）
- notes/   原理报告与规格笔记（T20_AutoCAD_final_report.md 为总报告）
- spec/    LibreDWG dwg2.spec 与 ViewStyle 单元测试字段顺序参考
- sample/  TZ_native4.dwg (69,605 B, md5 f99338a9f19d7c70d7f10f7502bb6ea3)
- evidence/ acdb24.dll 符号搜索 acdb24_stylesearch.json

运行方式（python3，需在 tools 目录下）
  cd tools && python3 -c "import sys;sys.path.insert(0,'.');from r2004_reader import Dwg; w=Dwg('../sample/TZ_native4.dwg'); print(len(w.read_section('AcDb:Handles')))"
  cd tools && python3 dwg_std.py 0x245 0x247
  cd tools && python3 t20_sweep_verify.py

结果：907/907 句柄对象三流闭合（标准/内置 860 + TCH 49，521 的两个对象重叠计数）。
含 14 段全部解压校验通过；对象语义除 AcDb:Header / AcDsPrototype_1b 外已完成。
