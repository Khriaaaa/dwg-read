# T20 类注册链：newAcRxClass（tch_kernal.arx）

## 新发现（本轮）
- 类名 `TCH_*` 是 **Wide 字符串 (L"...")**，不是 ASCII。tch_kernal 中 147 个 UTF-16 `TCH_*` 名称。
- `TCH_*` 不是 COM 专用：出现在 ARX 类注册的 DWG 类名实参里，也出现在实体选择过滤（TRBList）里。
  例：`TDbBaseWall::GetAxises` (0x1c0c17d0) 里 `TRBList(0x139c, L"TCH_WALL")` / `L"TCH_STRUBEAM"` 作为选择集类型名。
- **concrete 类的 rxInit 模式**（`TDbWall::rxInit` @ 0x1c1b7600，`TDbSlab::rxInit` @ 0x1c2e0f80）:
  ```c
  gpDesc = newAcRxClass(L"TDbWall", L"TDbCurveEntity", 0x21, 0xae, 1,
                        FUN_1c17e5a0, L"TCH_WALL",
                        L"\"TCH_KERNAL|缺乏解释器天正图形看不见, 请下载天正插件|网址: www.tangent.com.cn\"",
                        param_1);
  ```
  即：AcRx 类名 `TDbWall` ↔ **父类 `TDbCurveEntity`** ↔ **DWG 类名 `TCH_WALL`**；
  `0x21`/`0xae`/`1` 为固定注册参数（同 TDbSlab，推测 proxy flags + 版本/类标志）；
  错误/解释器提示统一为 `"TCH_KERNAL|缺乏解释器天正图形看不见, 请下载天正插件|网址: www.tangent.com.cn"`；
  `FUN_1c17e5a0` 为类描述回调（desc）。
- **abstract 基类**不吃 DWG 名：`TDbBaseWall::rxInit` @ 0x1c0c9c90
  ```c
  gpDesc = newAcRxClass(L"TDbBaseWall", L"TDbStruEntityBase", 0, NULL, NULL, NULL);
  ```
  → `TDbStruEntityBase` → `TDbBaseWall` 是纯 C++ 继承层；不会单独写入 DWG 类表。
- `TDbSlab` 父类为 `TDbEntity`（非 TDbCurveEntity）；层级见各自 rxInit 的第 2 实参。

## 对应 DWG 层面
- DWG CLASSES 段的类定义里，DWG 侧类名为 `TCH_WALL`/`TCH_SLAB`（由 acdb24 的 CLASSES 段按 acRxClass 名匹配）；
- 天正宿主插入/标记用的 `TCH_KERNAL|...` 文本与 DWG 类表里的 app name 对应。
- 需用真实天正写出的 DWG 验证：CLASSES 中 name = `TCH_*` 还是 `TDb*`。

## 待做
- 批量抽 rxInit 第 7 实参 `L"TCH_*"` 与类名/父类，生成映射表（表格式需解析 newAcRxClass 调用）。
- 产生天正 DWG 样本（VM 中载入 T20 后画墙存盘）验证 CLASSES / 对象流 / 加密。
