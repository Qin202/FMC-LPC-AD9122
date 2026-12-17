# FMC-LPC 双通道波形输出卡

#嘉立创EDA AI生态热身赛

面向 FPGA 实验室，用一块单宽子卡把母卡送出的两路 16 位波形转换成直流耦合、可接 50 Ω 仪器的模拟输出。项目从原理图、六层布板和可重复的电路仿真开始，最终需要母卡与仪器联测。

## 已确认的设计输入

- 通用 LPC，VADJ 1.8 V，10 mm 堆叠。元件全部与 FMC 插头同面，阻容感不小于英制 0402。
- AD9122，每路 1 GSPS，输出目标为 DC～200 MHz、50 Ω 端 1 Vpp。低温漂参考，PLL 同源分发至 DAC 与母卡。
- 每路 LMH6702 差分转单端，LM27762 产生运放正负电压。母卡 12 V 经降压和低噪声稳压向敏感电路供电。
- 仅在通过电源、净空、时序、输出、制造检查后放行。本项目当前处于设计阶段，不能直接投板。
## 目前完成到哪里

用嘉立创 EDA 专业版 4.1.128 打开 [主工程](hardware/FMC-LPC-AD9122.eprj3)，请保留同级 pcb、sch 和 panel 目录。八张原理图、150 个同面器件、六层 PCB 已布线。重铺 12 个铜区后，编辑器报告 0 项 PCB DRC 违规，包含 0 项未连接。此结论只针对 [检查记录](docs/pcb_check.json) 对应的文件。原理图仍有悬空、单端网络、网格和物料属性警告。

![六层板外层布线](docs/ground/board.png)

FMC 总线的 16 对数据、FRAME 和 DCI 已按平面铜线配到 34.000 mm，使用嘉立创原生圆弧。参见 [18 对分层图](docs/FMC34.png)、[实际画布](docs/bus_arcs.png)、[时钟与两路模拟路径](docs/differential_paths.csv)和[长度口径与局限](docs/rounded.md)。此目标不计过孔。按现有过孔模型估算，六对顶层直连信号比 DCI 早约 21 ps。

两路从 AD9122 到 SMA 的串联铜线均为 **34.750 mm**。运放前每臂 19.584 mm，运放后各 15.166 mm。[输出等长与延迟记录](docs/channel_match.md)提供嘉立创放大图和 8 组局部 CST 求解。补偿第二路极性后，加密网格与 LTspice 联合仿真在 20～200 MHz 八个检查点的最大群延迟差约 0.85 ps。此值尚待实测。

[嘉立创实图](docs/PCB.png) · [高速总线](docs/高速总线.png) · [模拟输出](docs/模拟输出.png) · [电源局部](docs/电源局部.png) · [AD9122 接地](docs/ground/IC.png) · [时钟](docs/ground/PLL.png) · [晶振定位](docs/ground/locator.png) · [调整对比](docs/ground/TCXO.png)

时钟采用 **杭晶 8122H 25 MHz TCXO 和 LMK04828BI**，母卡沿用 1.8 V 只写控制接口。[PLL2 分频设置](docs/lmk04828_25mhz.csv)中 P=3、N=40，输出目标为 1 GHz、250 MHz。寄存器表只含分频相关字段。

[接地、晶振和输出链验证](docs/ground/verification.md)收录 88 组历史 CST 局部求解，另有两档新晶振网格。AD9122 六个地脚对参考面的 1 GHz 阻抗下降约 70% 至 84%。新板 Y1 与 C40 的局部回路在 25 MHz 约为 81.36 mΩ。慢边沿条件仍有相噪风险，实测前不能保证抖动或 SFDR。

查阅 [目标验收表](docs/acceptance.md)、[设计与制造注意事项](docs/engineering.md)、[演示提纲](docs/demo.md)、[BOM](design/BOM.csv)、[FMC 选脚](docs/IO_map.csv)、[走线长度](docs/timing.csv)。开发记录可用 `git log --reverse --oneline` 查阅。

两路 TPS62130 的 L1、L3 使用长江微电 [FTC404020S2R2MGCA](https://item.szlcsc.com/41398071.html)（2.2 µH，C39676070）。见[选料和功率级验证](docs/engineering.md#降压电感)及[电源局部](docs/电源局部.png)。

## 开源许可

[GitHub 项目主页](https://github.com/Qin202/FMC-LPC-AD9122) 提供嘉立创 EDA 工程、BOM、测试及仿真资料。原创硬件设计与配套文档采用 [CERN-OHL-P-2.0](LICENSES/CERN-OHL-P-2.0.txt)，原创脚本、测试及仿真资料采用 [MIT](LICENSES/MIT.txt)。两者均允许商用、修改与再发布，请按对应许可保留必要声明。第三方库资源、商标、模型及工具遵循各自条款，具体范围见 [LICENSE](LICENSE)。

硬件设计 © 2026 Qin202，按 CERN-OHL-P-2.0 许可提供。设计未经实板验证，不提供担保。

## 复现检查

在仓库根目录使用 Python 3.10 以上版本。以下十项离线测试只需 Python 标准库。Windows 可通过下列命令安装 Python 并运行，已有 Python 时跳过第一行。

~~~powershell
winget install -e --id Python.Python.3.12
python tests/test_design.py -v
~~~

预期输出为 11 项 OK。也可单独运行以下案例。

|命令|输入和预期结果|
|---|---|
|python tests/test_design.py Design.test_pinmap -v|用分模块连接表检查 636 个定义，18 对信号逐端同名，H02、D30、D31 未接|
|python tests/test_design.py Design.test_geometry -v|150 个器件同面，QFN 邻件间隔至少 1 mm，实际过孔及最小孔径规则均通过|
|python tests/test_design.py Design.test_power -v|两颗 10 µF 和十三颗 22 µF 的封装料号正确，电源模块对齐，检查各区供电和热预算|
|python tests/test_design.py Design.test_buck_inductors -v|查 L1、L3 料号、开关端与输出端、1 mm 净距和 12 组 LTspice 数据|
|python tests/test_design.py Design.test_filter -v|两路滤波器物料匹配，41 组参数和 6 组走线模型的群延迟起伏都小于 0.21 ns|
|python tests/test_design.py Design.test_bus -v|36 根线按中心线弧长取至 0.001 mm 均为 34.000 mm，核对时钟极性与 ADS 直段阻抗|
|python tests/test_design.py Design.test_rounded_paths -v|逐段比对工程中的原生圆弧和导出表，核对两路 DAC 到运放的实际串联路径及两臂长度差|
|python tests/test_design.py Design.test_channel_match -v|从四条实际路径复算端接、差分段、单端段和全程长度，核对等长组、极性与 LTspice 结果|
|python tests/test_design.py Design.test_fab_snapshot -v|PCB 文件摘要和 DRC 快照一致，制版钻孔与导出坐标表一致|

上述测试读取工程和导出表，不会启动 EDA 或重新求解电路。PCB 变更后，重新铺铜、执行详细 DRC、导出走线和钻孔并核查后再更新记录。检查阈值用于本版回归，不代表仪器实测规格。

用下面的命令从复数 S 参数重新计算阻抗，并核对晶振布线、导体连接记录、电源铜面和 LTspice 数据。预期新增 8 项测试通过。原有 88 个模型、123 个局部测点、68 行六层结果，另含 8 组输出走线和 2 组 25 MHz 晶振区电磁求解。可在没有 CST 和 LTspice 的电脑上运行。重新建模和求解见[仿真说明](sim/ground/README.md)。

~~~powershell
python -m pip install numpy "shapely>=2.1"
python tests/test_ground.py -v
~~~

## 重新运行电路仿真

在 Windows 安装 ADI LTspice 26 和 Python 的 NumPy。按许可自行从 [TI 的 LMH6702 模型包](https://www.ti.com/lit/zip/snom144) 提取 LMH6702.MOD，内层若为 LMH6702.zip 请继续解压。保存为仓库下的 ref/LMH6702.lib，保留原始模型文本。本仓库没有分发厂商宏模型。LTSPICE 环境变量可指定程序完整路径。各脚本共用临时文件，请依次运行。

~~~powershell
python -m pip install numpy
python sim/run.py sim/filter.cir sim/filter200.cir sim/AD9122_LPF.asc sim/power.cir sim/pll.cir
python sim/sweep.py
python sim/routed.py
python sim/budget.py
python sim/buck_lc.py
python sim/ground/spice.py xo
python sim/ground/check_clock25.py
~~~

用 LTspice 打开 sim/AD9122_LPF.asc 可编辑电路。filter200 的 200 MHz 理想正弦输入示例在 50 Ω 上得到约 1.109 Vpp，未校准满幅。corners.csv 应有 41 行数据，routed.csv 有 6 行，pll_margin.csv 有 36 行。最初用于方案比较的 output.cir 和 response.cir 不对应最终 BOM。

单独复算降压电感只需 Python 标准库和 LTspice。运行 `python sim/buck_lc.py` 后，sim/buck_lc.csv 应有 12 行数据。新电感在 budget 条件下的峰值电流约为 0.915 A 和 1.078 A。模型范围限于固定频率、连续导通的功率级。

在有许可的 Keysight ADS 2027 环境中运行以下脚本。其他安装目录可预设 HPEESOF_DIR。预期生成 1200 个差分滤波器频点及 500 个耦合线频点。

~~~powershell
./sim/ads.ps1
python tests/test_design.py -v
~~~

ADS 的 30 mm 理想直线测试在 1 GHz 时差分阻抗实部约 97 Ω。完整通道还包括扇出、拐角、过孔及两端封装，不能据此判定整板阻抗已通过。
