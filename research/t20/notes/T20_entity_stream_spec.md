# 天正 T20 自定义对象 · DWG 持久化结构（tch_kernal.arx 2024，REA/Ghidra 2024-12 反编译）

## 0. 两层版本字节
`TEntityBase::DwgInFields` (0x1c460a00)：
1. `readInt8` → **objVer**（≤0x0c，>0xc 返回 0x12d）。
2. objVer ≥ 9 时再 `readInt8` → **g_nSaveTArchVer**（传给 `TgDataEncrypt::TD*` 的 ver）。
   - objVer 9 时该字节读入变量但未用于加密（`this[0x108]=0`，走明文）；objVer ≥10 时用字符串 `Layout2Wcs(ver, wcs)` 得到 seed `this[0x108]`。
3. 数据：
   - objVer<9：`AcDbDwgFiler` 裸读 `this+8`(double)、`this+0x10`(double)；两个 `AcDbSoftPointerId` 列表（this+0x20 / this+0x60，bitmask 字节 0x1/0x2 控制，ver>6 时计数 −5 / −3）。
   - objVer≥9：`TDReadDouble(ver, seed, filer, this+8/this+0x10)`、`TDReadItem(...)` 列表同构。
   - `4 < objVer`：`TEntityFields::DwgIn(this+0xa0, filer)` —— 通用字段表。
   - `5 < objVer`：`(this+0xd0)->vtbl[0x20](filer)` 子对象。
   - `7 < objVer`：字符串 this+0x118（`readString`，不加密）。
   - `objVer ≥10`：`TDReadItem(ver, seed, filer, this+0x120)` → **每对象 1 字节 key（hanzi/seed）**，即各 `TDb*::dwgInFields` 的第 2 参数。
4. 末尾 `filer->filerStatus()`。

## 1. TEntityFields / TEntityField（通用字段表，带类型标签）
- `TEntityFields::DwgIn` (0x1c457640)：`readInt32 count`，循环 count 次 `new TEntityField` → `TEntityField::DwgIn` → 追加到链表（this+8）。
- `TEntityField::DwgIn` (0x1c4bf550)：`Clear`；读 name(`readString`)；读 type(`readInt16` at +0x10)；`Init(this)`；然后按 type 读值：
  | type | 含义 | filer 虚表偏移 |
  |---|---|---|
  | 0 | bool | 0x168 |
  | 1/2 | char | 0xa8 |
  | 3 | uchar | 0x158 |
  | 4 | short | 0x118 |
  | 5 | ushort | 0x148 |
  | 6 | int32 | 0x108 |
  | 7 | uint32 | 0x138 |
  | 100 | 嵌套 TEntityFields | 递归 DwgIn |
  | 0x65 | wstring | 0xc0 |
  | 200 | double | 0x188 |
  | 0xc9/0xca | AcGePoint2d/3d | 0x198 / 0x1a8 |
  | 0xcb/0xcc | Vector2d/3d | 0x1b8 / 0x1c8 |
  | 0xcd | Scale3d | 0x1d8 |
  | 0xce/0xcf/0xd0/0xd1 | HardOwnership/SoftOwnership/HardPointer/SoftPointerId | 0x68/0x78/0x88/0x98 |
  | 0xd2 | AcDbHandle | 0xe8 |
- 该表是 `TEntityField` 对象（this+8 为 name 的 TWCString，+0x10 为 type）——用于 T20 自有实体持久化"字段字典"。

## 2. XDATA / XRECORD 数据（TDbXDataMap）
- `TDbXDataMap::Read(objectId, key, mode)` (0x1c45b9f0)：`acdbOpenObject` 后调对象版 Read。
- `TDbXDataMap::Read(AcDbObject*, key, mode)` (0x1c45ba70)：
  - `mode == 0`：`object->xData(key)` 取 resbuf → `Resbuf2XDMap(this, rb, 0, db)`。
  - `mode != 0`：`extensionDictionary()` → 字典 `getAt(key)` → **AcDbXrecord** → `rbChain()` → `Resbuf2XDMap(this, rb, mode, db)`。
- 即天正的附加数据存在对象的 XDATA（app 名 key）或扩展字典里的 **Xrecord**（按 key 命名），转换进 TDbXDataMap。

## 3. 完整读链（单个自定义对象）
```
DWG OBJECTS 段里的天正自定义对象（类名 TCH_WALL 等，CLASSES 段注册）
 └ TDbBaseWall::dwgInFields (虚方法, 每类一个; 0x1c0c8f20)
    ├ 基类链: TDbCurveEntity/TDbEntity/TDbObject → TEntityBase::DwgInFields
    │   ├ readInt8 objVer (≤0x0c)
    │   ├ readInt8 g_nSaveTArchVer (objVer≥9)
    │   ├ seed(this+0x108) = Layout2Wcs 或 0
    │   ├ TDReadDouble ×2；TDReadItem 指针列表 ×2
    │   ├ TEntityFields::DwgIn（count + (name,type,value)[]）
    │   ├ (shouldVer>5) 子对象 vtbl[0x20]
    │   ├ (shouldVer>7) wstring
    │   └ (objVer≥10) TDReadItem → this[0x120] 对象 key 字节
    ├ readInt8 字段版本 ver (≤2)
    ├ ver<2：AcDbDwgFiler 明文（"Start"/"Bulge"/... + SoftPointerId[]）
    └ ver==2：TgDataEncrypt::TDRead*(g_nSaveTArchVer, this[0x120], filer, ...)
               → 每值: readString 加密文本 → base26+XOR 解码 → _wtof/_wtoi
```
