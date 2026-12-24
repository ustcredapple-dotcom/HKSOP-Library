# 从光路工位到零件、图纸和采购页

**[现行 HX1 改制件和安装五金](fittings/README.md)**。电动套件请按套件编号取新版，原件表保留历史基准。

[从厂家原件与自制件重建装配 STEP](assemblies/README.md) · [302 套装配关系和缺件](assemblies/kits.md)

打开表格后，用浏览器查找套件 ID、型号或图号。点文件链接进入 GitHub 文件页即可下载。坐标、孔距及标称外形使用 mm。仅限工程审阅，尚未签发制造许可。

| 要查的内容 | 入口 |
| --- | --- |
| 套件使用哪些零件、各用几件 | [套件清单及三维文件](kits.md) |
| 自制件的版本、STEP、主图、打标和定位 | [零件图册](parts.md) |
| 商购件型号、采购页和厂家下载地址 | [采购表](buy.md) · [光学选型与附件](optics.md) |
| 板面尺寸、定位和孔型 | [33 个板型及 15,818 个孔位](boards.md) |
| 物镜、压电镜架、改制及转接环 | [逐型号目录](objectives.md) · [如何套用装配变换](objectives/README.md) |
| 舵机、控制板、螺钉、销和垫圈 | [电机和控制板](hiwonder/README.md) · [紧固件](fasteners/README.md) |
| 还缺什么 | [待补与受阻条目](gaps.md) · [覆盖统计](coverage.json) |

## 当前能取得的资料

主表 288 个自制件 ID 均可找到 STEP 和 PDF。四个打印支架的 PDF 只标注安装接口，另附毫米 STL。主表中 203 个 ID 有第一角法图纸，39 个沿用第三角法，46 个投影方式待核。另有 12 个专项零件，其中 8 个仍缺主图。板型里 18 款有 STEP，13 款有主图。

352 个套件中 346 个有配套物料，3 个附设计装配原件，302 个提供自建占位 STEP。未附独立模型的 47 项含 25 种可直接查子件的延长块。半英寸电动镜架 motor-05-90 的原文件未能完整传入，未用残缺实体出图。外购和标准件按 274 个非自制 ID 统计，有 111 个具体产品页和 128 个系列或候选页，35 个尚缺可靠链接。

## 从四个仓库开始

需要 Git、Python 3.11 或更高版本。下面假设两个工作树位于同一目录。Layer 的安装声明会从对应的另外三个项目安装匹配版本。工程附件在 Library 仓库中单独提供，普通 Python 安装包只带程序和轻量目录。首次下载后可以离线检索附件。厂商文件按各自条款在官网取得。

```sh
git clone --depth 1 https://github.com/ustcredapple-dotcom/HKSOP-Library.git
git clone --depth 1 https://github.com/ustcredapple-dotcom/HKSOP-Layer.git
python3 -m venv .venv
. .venv/bin/activate
python -m pip install './HKSOP-Layer[cad]'
lib="$PWD/HKSOP-Library/engineering"
hksop audit-library "$lib"
hksop propose HKSOP-Layer/docs/examples/standard-fiber.json --bundle optical
hksop verify optical
hksop-library engineering --root "$lib" --bundle optical --export mechanical
hksop audit-library mechanical
```

输出目录需使用新名称。保留两份资料。光学包的 board.svg、logic.svg、result.json 记录布局、光学目标和限制。工程包的 bom.csv 汇总机械数量，selections.csv 在原设计有选型表时逐工位列出光学候选。order.json 保留板面、工位姿态及限制。套件汇总行与下级物料不能重复采购，选装镜片、紧固件、接线、支承与板件也须按实物核对。调用前用 Layer 的 verify 核验原设计，导出不会代替这一步。

## 单查一个套件

```sh
hksop-library engineering --root "$lib" uma1-r10-mt-am1s5-h2-45 --buses 1 --export mirror
hksop audit-library mirror
```

同一 ID 可以重复给出。一个双轴电动镜架用两台 HX-30HM。BusLinker V3.0 数量跟随独立总线数，未指定时单列待核项。选型指定的打印方案和 H2D1-B、H2D1-S R3 旧机加工图存在工艺冲突，这两件在工程表内暂停制作。独立总线的供电、带载量、控制范围和工位净空仍需验证。

## 先核对文件用途

- [library.json](library.json) 兼容 HKSOP-Library/1。assets 内的文件以 SHA-256 命名。一个文件可被多个 ID 引用。以 manufacturing.drawing_pages 找公开 PDF 页码，原图页码另见 drawing_source。已去除与工程无关的签名或页面，保留原图摘要供追溯。
- step 是本项目的零件、板件或明确对应的设计装配原件。drawing 为对应的尺寸或审阅图。历史图采用的投影、标记、材料、粗糙度和公差须逐张确认。三根 L2 柱另有坐标变换或容器差异，按各自 evidence 复核。marking 是打标数据，不能直接用作铣削轮廓。
- reference 的 STEP 是自建的占位模型。instance_boxes 用各实体的局部尺寸和姿态建立外接盒。overall_box 用整件外接盒，包含开放曲面或实体过多的情况。它们会覆盖孔和空腔，不能用作原厂装配、定量干涉、光束净空或 CAM 输入。reference 的 PDF 主要用于定位。
- [suppliers.json](suppliers.json) 含独立的型号、链接与可核对的下载摘要。product 指具体型号，family 含系列与候选，必须核对采购号。跨厂对应和代理不代表可互换。厂商可能更新链接、限制自动访问或变更版次，摘要不一致时先复核。
- 物镜资料另有 [模块清单](objectives/manifest.json)。物镜占位、转接环和传动件保留各自的证据等级。原厂 CAD 和从原厂实体直接修改的板件未随库转载。

## 什么时候仍需补件

[原轻量目录](../hksop_library/directory.json) 的 components 和 kits 分别有 562 和 352 项，含历史 ID。这里还收录了微调机构、工具等专项记录，工程表单独计数。激光器零件与套件重名时，零件采用 part- 前缀。机械清单可能不含选装光学件、散装螺钉或线束。占位模型、空清单和受阻项均不能用于签发加工。挂接库前请核验版本，真实装配流程仍要求对应原件，不能把参考模型改名为 step 代替。
