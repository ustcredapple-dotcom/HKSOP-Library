# 可重复调用的器件模块

目录恰含两份文件，`module.step` 是整件，`mapping.json` 是可直接调用的 `{"models": [...], "document": {...}}`。文件名和摘要将二者绑定在一起。Creator 生成它们，Library 读取和检查它们，Layer 把外边界当成一个可摆放的器件。

`document` 使用 HKSOP/0.7。`root` 的 `in` 与 `out` 决定输入与输出，内部可有 `group`。`meta` 中包含四项必需信息。

| 键 | 含义 |
| --- | --- |
| `module` | `format = HKSOP-Module/1`、与文档一致的 `id`、`revision` 及 `evidence`。`teaching`、`nominal`、`measured` 都是作者声明，测量证据另核查 |
| `step` | `file`、`bytes`、`sha256` 用于检查 STEP 与声明的一致性 |
| `layout` | `size_mm` 是以局部原点为中心的保守 XY 包络。`height_mm` 是从安装基准到名义光轴的高度。`ports` 的键须与全部外端口完全一致 |
| `manufacturing_released` | 固定为 `false` |

一般平面模块的每个端口给出 `offset_mm` 和 `direction`。方向为局部 XY 中的单位传播方向，输入端也按来光传播方向书写。`holes_mm` 为可选的局部安装孔中心。`motorized` 为该模块的驱动能力标志，取 0 或 1。要求末端电动时，检查负责该端口的实际执行器，不在光束矢量中逐站累积这个标志。

一般模块按平面接口处理。旧版 `meta.mount.format` 仍用于核验归档。新建[原件预调模型](mounts.zh-CN.md)用 `HKSOP-PresetReview/1` 和独立文件名，不能作为普通可安装模块导入。多光高或非平面端口需要独立的坐标变换证明。
