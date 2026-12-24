# 紧固件与定位件的名义外形

在 [manifest.json](manifest.json) 的 `components` 表按元件 ID 查询。每项的 `file` 指向 STEP，`geometry` 对应 `models` 表中的尺寸和读回结果，`basis` 对应 `sources` 中的资料地址。尺寸单位为 mm。110 项记录共用 54 个外形，其中 5 项保留历史 ID。另 16 项在 `unknown` 中列出缺失的规格。

例如，`hardware-iso4762-m3x8` 使用 [Cap-M3x8.step](models/Cap-M3x8.step)。杆尾在 Z=0，轴线沿 +Z，头下承压面位于 Z=8，头顶为 Z=11。将承压面移至实际基准后，再按工位旋转。沉头件的长度含头高。销、螺母、平垫圈取下端面为 Z=0。GN 913.5 的塑料端在下方，伸出量按名义值建模。

## 选用限制

- `directory` 采用 [Library 目录](https://github.com/ustcredapple-dotcom/HKSOP-Library/blob/add019c632ad4f1b6d10aef2f135d2bc38efe66b/hksop_library/directory.json#L3130) 的尺寸或明确型号，按对应资料补充外形。相同几何允许复用，各自的材料、长度和装配要求仍需按 ID 核对。
- `head_reference` 的头部尺寸只用作排布参考。只写明内六角圆柱头的条目按 [ISO 4762 光头尺寸表](https://fullerfasteners.com/tech/iso-4762-12474-specifications-hex-socket-cap-screws/) 暂估，实际标准和头部纹路待核。A4 低头 M6×6 的头部依据见 [DIN 7984 尺寸表](https://www.tme.eu/Document/51db4ab3b87cee6ebe7947147359b49a/BN_2844.pdf)，该表未证实此长度和材质的供货。
- `candidate` 为待核的长度候选。`body_only` 只保留标称杆长，软端伸出量和受压变形另验。H2 R3 与 V7 的电机紧固件分别核对，不替用未定头型。
- 螺纹按光滑公称圆柱表示，未还原倒角、圆角、头部滚花和牙型。列出 `socket_depth` 时提供简化内六角凹槽，其余头部以外形占位。请另核工具通道、配合等级、有效牙深、沉孔余量和锁紧强度。

## 复核

在本目录执行 `hksop-creator inspect-step models/*.step`，核对各文件为一个正体积实体，外形尺寸见 `bounds_mm`。所有条目仅用于名义布局复核，不含配合验收或制造放行。

缩头、低头、沉头和软端分别参照 [Ganter GN 912.3](https://live-katalog.ganternorm.com/pdf/ganter/en/912_3.pdf?dispositiontype=attachment)、[NBK SNSS-M6-10-SD](https://www.nbk1560.com/en/products/specialscrew/nedzicom/miniaturescrew/SNSS-SD/SNSS-M6-SD/SNSS-M6-10-SD/)、[MISUMI CBS](https://my.misumi-ec.com/pdf/fa/2014/p2_193.pdf)、[DIN 7991](https://jmarfont.com/wp-content/uploads/2021/12/ARFONT-7991.pdf) 和 [Ganter GN 913.5](https://live-katalog.ganternorm.com/pdf/ganter/EN/913_5.pdf)。
