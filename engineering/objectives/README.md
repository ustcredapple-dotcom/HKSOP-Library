# 物镜、转接环与三压电镜架的装配资料

[物镜详情和附件](links.json) 按 471 个销售料号检索。[装配表](assemblies.json) 按 455 个 `ASM_` 编号查询装配关系。[文件清单](manifest.json) 按模块 ID 查询证据类型和校验值。路径相对本目录。尺寸单位为 mm。

## 怎样找到所需文件

以 Thorlabs RMS10X 为例，在 `links.json` 查 `TL_RMS10X`，打开 [厂家产品页](https://www.thorlabs.com/item/rms10x) 或使用记录的 `cad_url` 和 `drawing_url`。在装配表查 `ASM_TL_RMS10X`，读取 [物镜圆柱占位](cylinders/ENV_TL_RMS10X/module.step)、[转接环](parts/AD_RMS_SM1/module.step) 和 [单个促动器占位](actuators/P3_MT_AM1T.step)。三只促动器分别采用 `mounts.P3_MT_AM1T.actuator_to_frame` 的三个位置。动板和改制后板另按下文核对。

各双文件模块的 `module.step` 记录几何，`mapping.json` 记录版本、名义算例及 STEP 校验值。已安装四库与 CAD 依赖时，在本目录可运行以下命令。将 `replay-rms10x` 换成新的空闲目录名。

```sh
hksop-creator verify cylinders/ENV_TL_RMS10X
hksop-library read cylinders/ENV_TL_RMS10X | hksop trace --bundle replay-rms10x
hksop verify replay-rms10x
```

包级检查验证几何完整性、文件绑定和算例复现。此处提供独立模块，使用模块目录读取。原始 R1 整库的 `read --id` 清单另有绑定。

## 采购及原厂附件

资料截至 2026-12-22。Edmund Optics 的 358 个销售号按地区站商品编号和货号匹配，Thorlabs 的 113 个料号按厂家产品记录和产品页地址匹配。链接供核对与选购，地区、库存、修订和使用条款以厂家页面为准。

- 279 条含 `cad_url`。241 条由销售厂商按料号提供，28 条采用原厂对应型号，6 条依据官方别名、系统表或对应产品资料匹配。另 4 条 `cross_reference` 为跨供应商的同厂号参考，需要复核实物修订。
- `cad_sha256` 核对下载的 STEP 原始字节。34 个 ZIP 同时列出 `cad_archive_sha256`、`cad_member` 及原厂页面，先比对 ZIP，再比对所列 STEP 成员。哈希不符需重新核对版本和基准。
- 238 条含图纸地址，包括上述 4 条跨供应商参考。另 27 条 `reference_kind=system_catalog` 提供系统手册或系列目录，需自行核对具体版本和适用型号。原厂附件按供应商条款获取。

## 模型的证据范围

| 位置 | 数量 | 适用范围 |
| --- | ---: | --- |
| `parts/AD_*` | 24 | R1 自制转接件候选。螺纹用光滑圆柱预留，配合和公差待验 |
| `envelopes/EO_*` | 176 | 根据规格和手册尺寸建立的名义包络，部分缺螺纹段或肩位 |
| `envelopes/TL_*` | 8 | 按尺寸图简化重建的轮廓，详见模块中的省略说明 |
| `radial/` | 71 | R1 按 CAD 轴向分段最大半径自建回转占位，径向加 0.03 后按 0.02 向上取整。采样不能证明保守净空 |
| `cylinders/ENV_*` | 200 | ENV-R1 简化圆柱，编号去掉 `ENV_` 后可查原销售号。按 R1 轴向跨度和最大采样半径建模，半径加 0.03，半径和长度按 0.01 向上取整 |
| `actuators/` | 2 | 自建 PTP09D 促动器、球头及螺母简化件，每种镜架采用对应的接触至止挡长度 |
| `optics_only` | 16 | 缺可靠轴向长度或直径，保留资料和光学算例，未建立实体 |

部件数不代表采购数量。物镜占位模型的几何与光学算例分别使用，光学计算口径和通光空间均须独立核查。物镜圆柱的轴线沿局部 X，X=0 位于轴向中点，Y=0、Z=半径为轴心，Z=0 为底部切面。圆柱会填充真实空腔和接合区，可能与相邻零件重叠。使用 `envelope_to_frame` 已补偿与原 R1 高度之差。

## 装配矩阵与后板改制

装配表的原点在镜架前板螺纹入口，+X 指向镜架后方，+Z 向上。矩阵为按行排列的 4×4 刚体变换，左乘源文件局部坐标列向量 `[x,y,z,1]`。

1. 使用随附占位模型时，读取 `envelope_module` 和 `envelope_to_frame`。使用另备的原 R1 模块时，比对 `r1_module_sha256` 后应用 `r1_module_to_frame`。其中 `r1_method` 描述原 R1 处理方式。
2. 有 271 组提供 `supplier_to_frame`。应先将厂家 STEP 与 `supplier_step_sha256` 比对。此矩阵只变换坐标，不封闭开放曲面。八款按图重建的物镜缺少对应的厂家姿态，不套用简化模型的矩阵。
3. 转接环按 `adapters` 下的 `module_to_frame` 装入。镜架按 `mounts` 查询，采购页、STEP 与尺寸图在 `supplier`。先核对原始 STEP 摘要，从该版 MT-AM1T 或 MT-AM2T 提取前后板。零起算实体序号仅供原版 Open CASCADE 读取顺序参考，实际要核对形状。原坐标减 `origin_in_step_mm` 得到镜架坐标。
4. 后板方案保留三处促动器轴线，拆去原手调套筒，沿 X 方向预留直径 8.64 通孔和前侧直径 14.24 螺母沉孔，名义剩余夹持厚度 8。见 `rear_modification`。每个轴位的局部原点为球心，分别应用 `actuator_to_frame`。两副板的 `review_plate_hashes` 为原评审版本追溯值，重新导出后字节可能改变。

本目录未随附原厂前板和基于原厂实体切孔的后板。原厂 STEP、三维占位、尺寸图均不构成制造放行。装配表中 52 组另有 `review` 记录。球头接触、螺纹旋合、锁紧、预压、拉簧、线缆、行程、载荷和净通光均需按实物复核。未提供可用于下单加工的公差图。
