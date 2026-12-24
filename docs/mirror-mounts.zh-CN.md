# 镜架选型与一英寸电机驱动杆

`hksop-library mirror` 和 `hksop_library.directory.mirror_mounts()` 返回带镜架、底板、镜片基准和安装孔的总装候选。优先选择已匹配的多功能板，其次优先 LBTEK。无尺寸限制时优先一英寸，同类优先主选和 45° 镜面。候选供工程审阅，实测前不承诺标定、行程、有效通光或加工放行。

单查裸镜架推荐时使用 `hksop_library.catalog.select_mounts(diameter_mm=25.4)`，首项为 `MT-AM1S5`。兼容接口 `catalog.select("mount", None, ...)` 按 SKU 字母序枚举全部匹配项，不表达推荐优先级。

## 按工位选总装

| 需求 | 选择条件 | 对应的 45° 总装 ID |
| --- | --- | --- |
| 手动调节 | 默认 | `uma1-r10-mt-am1s5-45` |
| LBTEK 双电机 | `--actuation motorized` | `uma1-r10-mt-am1s5-h2-45` |
| LBTEK 前摆 | `--motor-position front` | `uma1-r10-mt-am1s5-h2-flip-45` |
| 工术 LL 后置 | `--model LL --motor-position rear` | `uma1-r10-louc1-ll-motor-45` |
| 工术 LL 前置 | `--model LL --motor-position front` | `uma1-r10-louc1-ll-motor-front-45` |
| 工术 DR 后置 | `--model DR --motor-position rear` | `uma1-r10-louc1-dr-motor-45` |

表中每款另有 0° 镜面姿态。按 `--surface-deg` 指定镜面角，按 `--normal-deg` 指定有向前法线。镜面角以 180° 为周期，前法线以 360° 为周期。比如 45° 的 LBTEK 前摆版前法线为 −45°，LL 前置版为 135°，两者反射面朝向相反。应同时核对入射方向和机械旋转。

```python
from hksop_library.directory import mirror_mounts

items = mirror_mounts(
    diameter_mm=25.4,
    thickness_mm=6,
    height_mm=62.5,
    model="LL",
    motor_position="front",
    normal_deg=135,
)
if items:
    chosen = items[0]
    print(chosen["id"], chosen["mount"]["driveRodIds"])
    print(chosen["layout"]["opticalCenterMm"])
```

显式指定的口径、厚度、光高、驱动方式、前后位置、型号、品牌和板型均为筛选条件。指定 `front` 或 `rear` 默认只找电动版。未匹配时 Python 返回空列表，命令行保留空候选和 `selected=null`。约束无法满足时保留缺口，走[Creator 交接](mounts.zh-CN.md#逐站交接合同)。专用刀口、翻转、光纤耦合等机构保留各自用途。半英寸镜架仍用已有专用接口。

## 一英寸只备两种驱动杆

**查阅本节时请同时核对 [HX1 新尺寸](../engineering/fittings/README.md)**。此表记录旧件，HX1 装配按工位单独选用改件。

[电机与制作记录](mirror-drive.zh-CN.md)列出 Hiwonder HX-30HM 和 BusLinker V3.0 的选型依据、接线、支架打印、驱动杆原图要求和带载待验项。按总线分配控制板，按总装分配两台舵机。

| 轴位 | 每套 | 标准 ID | 名义总长 | 六角段 |
| --- | ---: | --- | ---: | ---: |
| 原低位调节轴 | 1 | `custom-motor-h2d1-l-r2`（H2D1-L） | 46.731689 mm | 41.731689 mm |
| 原高位调节轴 | 1 | `motor-adapter-m3`（M3toH2-11） | 11 mm | 6 mm |

两款均为 M3×0.5，螺纹端名义长度 4 mm，凸缘 Ø4 × 1 mm，H2 驱动段对边 1.98 mm。镜架原有精密调节螺钉保留。半英寸、两英寸以及其他用途的驱动件保持各自规格。

- LBTEK 保持现有电机安装高度。工术 LL、DR 的原低轴使用 44.02 mm 杆。更换时让这一侧电机安装面相对原位上移 2.711689 mm，保持六角插深。直接将长杆拧进旧平桥会顶底。
- LL、DR 后置共享 `KS1-M01-H2D1-R1` 桥板和 `KS1-M02-UMA1-R1` 支脚。以 LL 为基准，装 DR 时桥板绕竖轴旋转 180°，高台始终靠原低轴。
- LL 前置用 `LLF1-UMA1-R1` 一体支架，省去独立桥板和支脚。两台电机绕各自输出轴转向前方。该支架、后置桥板均保留 5 mm 夹持厚度与四颗 M2×10 电机螺钉。
- 每个总装在 `mount.driveRodIds`、`driveRodLengthsMm`、`lowRailOffsetMm` 保留配对数据。十个名义总装逐轴读回的 H2 插深均为 1.80 mm，LBTEK 孔底余量 1.20 mm，工术 1.248 mm。实物需核对公差、有效螺纹、相位、零位、行程和带载表现。

## 光心与安装

面包板四孔和光心分别读取 `layout.mountingHoleOffsetsMm`、`layout.opticalCenterMm`。两者按同一刚体旋转。碰撞矩形只用于初筛。新增装配以 62.5 mm 为名义光高，其他姿态以记录为准。

- MT-AM1S5 使用 UMA1-R10。Ø25.4 × 6 mm 参考镜片的前表面沿法线偏 +0.20 mm。
- LOUC1-LL 用 S5 孔列，前法向 +0.093406 mm、横向 +0.0038 mm。保留该偏置，无需为此另加微调块。三个 LL 滤片姿态与反射镜分开选取。
- LOUC1-DR 用 AM1 孔列，前法向 −1.806003 mm、横向 −0.0038 mm。应重算落孔和光路。
- 工术原厂模型含开放曲面。LL 的 45° 姿态下，名义 Ø16 mm 光束在一侧与镜架曲面相交。实际可用口径随方向和光斑而变。前摆版也需核对遮挡。`opticalSlots` 描述选装镜片尺寸。
- 一英寸固定架的 H62.5 版叠加 0.40 mm 同孔形垫片。3.2 mm 双色片使用自身光面，保留透射支路。两英寸继续用 UMA2 系列的匹配孔组。

## 维护与旧项目

`search` 默认隐藏已替换和带历史标识的版本。指定完整旧 ID、使用 `show` 或添加 `--include-legacy` 可追溯原记录。原算例继续可回放。换装时将 `supersededBy.yawCorrectionDeg` 加到旧机械角，按新光心和孔位重新验算。若 `holderChanged` 为真，还须复核镜架能力。旧杆件的 `requiresMatchedSupport` 指明需要匹配支架。

新增一英寸电动反射镜时，引用表中的两个物料 ID，各一件。保留有向光面、板型、实际偏移、支架姿态和标定状态。变动后运行 `python -B -m unittest discover -s tests`。在[工程目录](../engineering/README.md)核对支架、驱动杆、图纸和物料。含厂商件的参考模型不能代替原始装配 STEP，另核紧固件和实测记录。
