# HX1 电机支架、驱动杆和安装五金

[8 页 A3 复核图](HX1-drive-and-slots.pdf) · [按工位下载改件 STEP](parts.md) · [几何依据](HX1-machining-notes.md) · [逐套五金和缺口](hardware.md) · [10 套新增硬件检查](hardware-check-10.json)

## 先取对应版本

一英寸标准方案包括 MT-AM1S5 后置与前摆、LOUC1-LL 后置与前置、LOUC1-DR 后置，各有 0° 和 45° 两种姿态。按工位选用支架和杆件。LL 与 DR 的近端槽方向不同。存在外缘补料或者机壳局部让位的支架应重制，旧件上直接扩槽无法得到该形状。

| 项目 | 试装名义值 |
| --- | --- |
| 标准支架近轴短槽 | 宽 2.40，长 3.243，端 R1.20，沿机身长边正负 17.242° |
| 标准支架远轴短槽 | 宽 2.40，长 2.656，端 R1.20，平行机身长边 |
| 一英寸低轴与高轴杆 | 总长约 49.552 和 13.820，肩部增加约 2.820，保留镜侧六角插深及相位 |
| 五构型十套安装位 | 20 台 HX-30HM，40 处腰槽。支架夹厚 5，名义 M2×10 伸入 5 |
| 复核前提 | 尺寸单位 mm。几何来自指定厂家 STEP，同型号实物的孔距和孔深待测 |

以上槽长含两端圆弧。其他系列须按对应 plans 文件复核，不能直接套用表内尺寸。两端的槽分别连接旧孔中心和实测 CAD 新孔中心，长向留有余量。主十套的最小名义槽边余量约 1.044 mm。两侧的 M2 连接尚未完成实物确认。近端 Ø1.6 可能为攻丝底孔，远端 Ø2.2 在伸入范围有间隙，不能当作已确认的 M2 内螺纹。装配前必须核实实际紧固方式、承压、电机伸入量、全行程、力矩及线束。

## 从原件到装配

按[四库安装说明](https://github.com/ustcredapple-dotcom/HKSOP-Layer/blob/main/docs/kits.zh-CN.md)准备环境。从四个仓库的共同上级目录运行。各次输出使用新目录。

```sh
lib=HKSOP-Library/engineering
hksop-creator assemble-kits sample uma1-r10-mt-am1s5-h2-45 --root "$lib" --cache stock
hksop verify sample --kits "$lib"
hksop-creator check-fittings sample --root "$lib" --all-parts
hksop-library engineering --root "$lib" uma1-r10-mt-am1s5-h2-45 --buses 1 --export shop-review
```

装配待核时生成命令返回 1，随后查看 review.step 与 report.json。工程包的 HX1 目录列出各工位的 STEP、图纸和五金，不要拿旧杆或旧支架直接加工。全量可用 `hksop-creator assemble-kits batch --all --compress-step --root "$lib" --cache stock --workers 4`，再运行 `hksop verify batch --kits "$lib"`。每个 ZIP 只含一件 STEP。解压后可在 CAD 软件打开。厂家原件按供应商条款在使用者电脑上取得，仓库只提供自制改件、安装变换、复核依据和程序。

## 如何解读核验

- 63 套旧电机设计有 136 台电机。20 台有本版选型确认，余下 116 台按 HX-30HM 进行候选试配，不证明旧实物为该型号。所有实际记录见 [index.json](index.json)。原源文件、厂家原件以及改件分别校验。变更只应用于指定实例。
- 每套按既有实例、增补实例和未定位物料三栏守恒。七套早期模型新增 52 个 M2 试配位置，按 5 或 7 mm 夹厚选用 10 或 12 mm 总杆长。另有 52 个面包板固定位置按伸入 6 mm 作条件试配，板厚、母板孔及有效牙深待定。无孔位、缺接收件或紧固长度冲突的条目不猜放。
- MOP-50 的两端是[厂家随杆紧定螺钉](https://images.lbtek.com/mall/product/MOP-50-Folm4vMUn9ipKcv5G8aJ1V_sVahY.PDF)。四组接杆共 32 个既有端件已经绑定，旧 BOM 中同位置的八颗圆柱头螺钉不得另购。该修正只适用于这四套。PC-AOD 的两根定位销同样来自原有 AMP-1R。
- HX1 主十套新增五金对现有邻件做外形初筛和 447 对实体求交。74 对名义螺杆与接收件存在相交，交集在指定杆身包络内，实际牙型和紧固状态仍待确认。缺失厂家件及开放曲面不参加闭合实体求交。几何覆盖量、实物装配和生产放行须分别判断。所有资料均为审阅版。
