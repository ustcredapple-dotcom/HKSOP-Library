# HKSOP Library

[HX-30HM 短腰槽和驱动杆](engineering/fittings/README.md) · [改件 STEP](engineering/fittings/parts.md) · [五金覆盖](engineering/fittings/hardware.md)

[按装配关系重建 302 套 STEP](engineering/assemblies/README.md) · [厂家和零件来源](engineering/assemblies/sources.json)

**[工程资料与按光路导出](engineering/README.md)** · [自制件 STEP 和图纸](engineering/parts.md) · [商购件](engineering/buy.md) · [套件和数量](engineering/kits.md) · [物镜](engineering/objectives.md) · [缺项](engineering/gaps.md)

**按 ID 找器件，按端口找能力，按证据决定能否用于设计。** 日常摆放以完整模块为单位。例如光高 62.5 mm 和 75 mm 的两个装配版本应保留各自的几何、映射和版本。镜片提供光学性质，镜架提供可调范围，执行器提供控制能力。

[镜架选型与一英寸通用杆](docs/mirror-mounts.zh-CN.md) · [公开目录](hksop_library/directory.json) · [光学映射词典](docs/maps.zh-CN.md) · [28 类关系](hksop_library/families.json) · [LBTEK 选择表](hksop_library/lbtek.json) · [封装接口](docs/module.md) · [可调器件与回装](docs/mounts.zh-CN.md)

Layer 与 Creator 共用[逐站交接合同](docs/mounts.zh-CN.md#逐站交接合同)。标准件不能满足时，先按原 LX7、AI21、L50 组合求解。回执必须覆盖全部工位，保留未完成的设计与受阻的实模。

## 先找到对应的证据

| 入口 | 本次公开范围 | 可用于 |
| --- | --- | --- |
| `records` | 300 条整理记录，含 23 个理想模型 | 检索名称、型号与版本 |
| `components`、`kits`、`boards` | 562 条零件、352 条组件、33 条板件目录 | 查 ID 和类别，部分含名义光高和驱动类型 |
| `kits.tier` | 主选 144，备选 75 | 布局候选筛选 |
| `teaching` | 183 个可回放的局部算例，覆盖全部 144 个主选 ID 和部分备选、历史 ID | 检验端口、单位和正反算，不能代替逐件标定 |
| `ideal` | 23 个理想模型 | 估算光程、群延迟、偏振、光斑等 |
| `standard_kits` | 21 个原有标准光学装配姿态 | 在原模型的适用域内调用 `bench_kit` |
| `lbtek` | 89 个 LBTEK 记录，另列 3 个未证实可互换的代理记录 | 以 LBTEK 为优先来源，按波段、类别和口径筛选 |
| `lbtek_candidates` | 28 个另行整理的厂家候选及产品链接 | 查证候选，两项厚度冲突保留，未自动绑定任何组件 |
| [`objectives`](#商用物镜与三压电镜架) | 471 个物镜料号，关联 455 个名义装配 | 查物镜、转接件和镜架，运行正算或读取本地模块 |

这些索引存在重叠，不能相加作为库存。轻量目录按字段选取。仓库的 engineering 目录另附自制模型、图纸、套件物料及采购证据。厂家名称和链接用于核对来源，产品性能按对应型号、波段和使用条件复核。

## 选择镜架

按镜片尺寸、光高、镜面角、朝向和驱动方式匹配总装，再优先选多功能板和 LBTEK 镜架。手动默认 MT-AM1S5 配 UMA1-R10，电动默认同型号的 H2 版。指定前置、后置或工术 LL、DR 时保留明确要求。没有合适的装配时 `selected` 为 `null`。

```sh
hksop-library mirror
hksop-library mirror --actuation motorized --diameter-mm 25.4 --surface-deg 45
hksop-library mirror --model LL --motor-position front --surface-deg 45
hksop-library mirror --role dichroic --diameter-mm 25.4 --thickness-mm 3.2
```

一英寸电动镜架每套用一根 H2D1-L 和一根 M3toH2-11。工术换杆时搭配台阶支架。参见[杆件、支架和光面基准](docs/mirror-mounts.zh-CN.md)。旧 ID 仍可用 `show` 查阅，批量检索旧版时使用 `search --include-legacy`。

五种一英寸电动构型均选用两台 **Hiwonder HX-30HM**，每条独立总线配一块 **BusLinker V3.0**。UMA1-R10 是机械安装板。用 `mount.motorDrive` 查选型和验收状态，按[电机、控制板与制作记录](docs/mirror-drive.zh-CN.md)核对打印支架、自加工驱动杆和接线。

```sh
hksop-library show uma1-r10-mt-am1s5-h2-45
hksop-library show hiwonder-hx-30hm
hksop-library show hiwonder-buslinker-v3
```

## 先查安装基准

`hksop-library show uma1-r10-mt-am1s5-45` 给出该装配的目录条目。`entries.kits.layout` 保留底座孔偏移、光心和静态包络等可公开的安装接口。立方分束器的分光面角度取 `pbsDiagonalAngleLocalDeg`。部分构型的 `opticalSurfaceAngleDeg` 相差 90°，不可代用。光高在 `entries.kits.opticalAxisHeightMm`。同一 ID 的 `teaching` 只提供算例。检查 `placementAllowed`、修订、适用口径与选装镜片。具体排板与验收规则由 [Layer](https://github.com/ustcredapple-dotcom/HKSOP-Layer) 维护。

- 在 144 个主选 ID 中，137 个提供非空孔位。主选与备选合计 207 个有孔位，全目录含历史条目共 252 个有孔位。没有给出的字段保留未知，不能由另一个型号补齐。`status` 为 `blocked` 或 `reference` 的套件不能按已有可用装配参与验收。
- `mountingHoleOffsetsMm` 和 `opticalCenterMm` 都在同一个安装基准下。旋转套件时一起旋转。落孔后按光心计算传播。UMA1 的柱轴与光心可能有偏移。以各装配的实际光面基准为准。后置 MFT 头的参考点沿局部 Y 偏 9.55 mm。
- `collisionBoundsMm` 给出向外取到 0.1 mm 的静态矩形，适合早期排除冲突。实际外形、运动范围、工具与光束净空另验。`opticalSlots` 只保留几何选配信息。镜架、所装光学件和实测标定各自有独立证据。
- 已登记板型有明确 `pitchMm` 和 `edgeOffsetMm` 时保留这两项。真实板的缺孔、沉孔和禁用区仍需读对应版本的完整孔表。参见[逐孔表和板件图](engineering/boards.md)。

## 原件微调

`hksop-library mount-blocks` 列出 [8 种原有调节机构](docs/mounts.zh-CN.md)。按原库型号、修订、接口和 STEP 校验值选择。`hksop-library read` 可以复核工位的两文件评审包。回读成功不解除装配限制。

## 从端口到算例

```sh
python3 -m pip install .
hksop-library summary
hksop-library search 电动反射镜 --table kits
hksop-library mount-blocks
hksop-library search --field tg
hksop-library trace ideal-delay
hksop-library show uma1-r10-mt-am1s5-h2-flip-45
hksop-library route uma1-r10-mt-am1s5-h2-flip-45 +Y
hksop-library route uma1-r10-mt-am1s5-h2-flip-45 +X
hksop-library solve uma1-r10-mt-am1s5-h2-flip-45
python3 -B -m unittest discover -s tests
```

该 45° 模块的 `+Y` 入射沿 `+X` 出射。`+X` 入射打到背面，状态为 `blocked`。未列明的方向返回 `unknown`。`route` 只查名义方向，实际命中、光斑和净口径另验。`solve` 展示在正面局部坐标系内反求入射角的教学问题，算例的输入变量不能当作电机行程。

80 个主选算例只覆盖名义正面光线或升降段，另 64 个是附条件的子问题。查看 `show` 获取假设、缺口和省略端口。它们没有被作为同 ID 标定器件注册。已有 `bench@1` 等物理操作和通用程序继续独立维护。

已安装 Layer 时可以把同一份请求直接交给它。

```sh
hksop-library request ideal-delay | hksop trace
hksop-library request uma1-r10-mt-am1s5-h2-flip-45 --for-action solve | hksop solve
hksop-library read ./module | hksop trace
```

`read` 验证两份文件、STEP 摘要和映射结构。几何干涉、可调性和光学验收属于 Layer 的工程检查。

## 商用物镜与三压电镜架

[物镜索引](hksop_library/objectives.json) R1 收录截至 2026-12-22 整理的 Edmund Optics 358 个料号和 Thorlabs 113 个料号。按销售料号检索，每个结果只列一次。用 `assembly` 查看装配，用 `adapter` 和 `mount` 追查共用件。

```sh
hksop-library search RMS10X --table objectives
hksop-library show TL_RMS10X
hksop-library show ASM_TL_RMS10X
hksop-library show AD_RMS_SM1
hksop-library trace P3_MT_AM1T
hksop-library request EO_43_904 | hksop trace
```

- 455 套装配共用 24 款转接件和 2 款镜架。镜架在麓邦 MT-AM1T（SM1）或 MT-AM2T（SM2）基础上改制后板，各配 3 个 PTP09D。R1 尚无确认能直接旋入 SM1 的物镜。
- 403 个料号为 `reference`。另有 52 个带装配的料号需复核，16 个仅有光学算例，均为 `blocked`。具体原因见 `entries.objectives.limitations`。所有记录的 `geometry.placementAllowed` 均为 `false`。
- 物镜和装配共用同一光学算例。镜架算三点小位移，转接件算直径余量。以上均为名义正算，不能证明装配可行、校准有效或制造放行。

另有 Creator R1 完整包时，可按 ID 读取 936 组原件中的一组。路径指向含 `SHA256SUMS.txt` 的包根目录。读取时依次核对清单版本、映射摘要、模块 ID 和 STEP 绑定。单个模块目录仍使用 `hksop-library read ./module`。

```sh
hksop-library read ./objectives-r1 --id ASM_TL_RMS10X | hksop trace
```

维护时在 `parts` 中每个料号写一行，按 ID 引用 `adapters` 与 `mounts`。`objectives.index()` 将其展开为 `HKSOP-Library/1` 记录。裸件 `layout` 与装配 `kit_layout` 依次为 X、Y 跨度、光高、端口 X 偏移（均为 mm）和 X 传播符号，输入输出共用基准。`mappings_sha256` 取清单中以 `/mapping.json` 结尾的原始行，按字节排序，每行补一个 LF 后合并计算 SHA-256。

## 四个项目怎样分工

| 项目 | 它负责回答的问题 | 交给下游的内容 |
| --- | --- | --- |
| [Language](https://github.com/ustcredapple-dotcom/HKSOP-Language) | 给定的输入、输出和约束能否同时成立？ | 带单位的 V/F/C、组合、正算、反求与证据 |
| [Library](https://github.com/ustcredapple-dotcom/HKSOP-Library) | 有什么器件？它暴露什么端口和可调能力？ | 型号、模型、工作范围、证据等级、模块读取接口 |
| [Creator](https://github.com/ustcredapple-dotcom/HKSOP-Creator) | 如何把一个新器件交付成可复用模块？ | 一份完整 STEP 和一份与之绑定的映射 JSON |
| [Layer](https://github.com/ustcredapple-dotcom/HKSOP-Layer) | 如何把需求变成能检查的俯视布局？ | 候选选择、光路连接、工程规范、摆放、复核和图纸 |

[Planner](https://github.com/ustcredapple-dotcom/HKSOP-Planner) 独立处理上游空间规划，给出台面和接口条件。已有明确边界时，直接从 Layer 开始。现有模块足够时，无需重新运行 Creator。

依赖方向为 `Library → Language`、`Creator → Library + Language`、`Layer → Library + Language`。Creator 与 Layer 通过模块文件交接，Layer 调用已封装的模块，内部旋钮需要追查时沿原始图展开。

Offline device models and a public directory. Teaching projections are kept separate from evidence about individual assemblies. Supplier files and private project data remain outside this repository. See [LICENSE](LICENSE).
