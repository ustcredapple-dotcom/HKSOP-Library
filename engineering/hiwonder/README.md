# 幻尔电机及控制板占位

本目录按 [Library 选型](https://github.com/ustcredapple-dotcom/HKSOP-Library/blob/add019c632ad4f1b6d10aef2f135d2bc38efe66b/docs/mirror-drive.zh-CN.md) 的两个确切料号，采用厂家公开尺寸自行建立矩形占位。文件校验值和朝向见 [manifest.json](manifest.json)，坐标原点位于各自包络底面中心，单位 mm。

| 产品与料号 | 参考模型 | X × Y × Z |
| --- | --- | --- |
| [HX-30HM，21100237](https://www.hiwonder.com/products/hx-30hm) | [无舵盘](models/HX-30HM-body.step) | 25 × 35 × 45 |
| 同一舵机的可选配置 | [带双侧舵盘](models/HX-30HM-horns.step) | 25 × 39 × 45 |
| [BusLinker V3.0，21090270](https://www.hiwonder.com/products/buslinker) | [含器件的控制板](models/BusLinker-V3.step) | 42 × 33 × 15 |

[舵机尺寸图](https://cdn.shopify.com/s/files/1/0084/2799/5187/files/HX-30HM_120bf750-a1f0-4a0f-85a5-ef3bed342390.jpg?v=1784973642) 分别给出带盘和无盘的跨度。选定构型后只使用对应的一件。Y 沿输出轴方向，轴心位置、端部及连杆配合另核。带盘模型不代表镜架实际采用舵盘。

[控制板尺寸图](https://cdn.shopify.com/s/files/1/0084/2799/5187/files/09_0428a827-dd98-4260-ba20-13fd58d97438.jpg?v=1764066690) 和[使用手册第 1.4 节](https://wiki.hiwonder.com/projects/BusLinker/en/latest/docs/1_BusLinker_V3.0_Servo_Debugging_Board_User_Manual.html) 给出 36 × 28 的安装孔距。孔中心相对板边的完整定位待核，保留实心占位。

可在本目录运行 `hksop-creator inspect-step models/*.step` 复查各文件一个正体积实体及其边界。连接器、线束弯曲半径、紧固件凸出及运动范围需另留空间。仅供名义占位，不用于确认装配和加工。
