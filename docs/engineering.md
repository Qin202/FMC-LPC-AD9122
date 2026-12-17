# 设计复核与制造注意事项

## 接口及机械

通用单宽 LPC，VADJ 1.8 V，配对堆叠 10 mm。全部器件在 FMC 插头侧。J2 与 J3 的中心 x 为 20、43 mm，间距 23 mm，中点 31.5 mm。SMA-KE 跨 1.6 mm 板边，底面接地焊脚仍需焊接。未装 FRU EEPROM，H02 在位检测和 D30、D31 的 JTAG 旁路按要求不接。有些母卡可能不使能电源或中断 JTAG 链，使用前须核对具体母卡。不能据此声明全面符合 VITA 57.1。

[Samtec ASP-134604-01 图纸第 2 页](https://suddendocs.samtec.com/prints/asp-134604-01.pdf#page=2) 给出的本体长 55.78 mm，定位凸耳外伸 0.89 mm、宽 1.52 mm。P1 旋转 180° 后中心为 (31.50, -2.01) mm。库中凸耳的外伸轮廓曾让器件边界与左下 R2.9 禁布区相交。这里将凸耳按原厂尺寸单独置于锁定的文档层，锁定 P1 并保留原圆形禁布区。PCB DRC 不再将此图元当作 P1 本体。另用 test_mechanical 检查实际矩形角点，最近半径 2.994 mm，标称余量仅 0.094 mm。这个余量未计螺柱直径、定位孔游隙、器件及贴装公差。移动或更新 P1 必须同时更新凸耳并重做干涉检查。实物合装确认前不放行。

[钻孔回读](drills.csv) 包含 4 个 Ø2.70 mm 安装孔与 2 个 Ø1.27 mm 定位孔。361 个过孔钻径 0.30988 mm，导出表最小外径为 0.45212 mm。U1、U4 裸焊盘内分别为 9、14 孔。U5 为 2 孔，U6 和 U8 各 4 孔，U9 至 U12 各 2 孔。合计 41 个裸焊盘内过孔。报价时确认树脂塞孔、磨平盖铜及钢网分窗，普通敞孔有吸锡风险。制版包的通孔总表和过孔分表相互重叠，不能叠加计数。

## 叠层与时序

圆弧改版的 [平面线长及检查方法](rounded.md) 以 PCB 的直线和原生圆弧为准。18 对总线只按平面长度配平，采样时钟与送母卡的时钟分别按各自路径配平。[两路模拟输出](channel_match.md)在对内及通道间均配平，串联总铜长均为 34.750 mm。用脚本复算时须同时读取 routes.csv 和 arcs.csv。

参见[本版晶振布线、接地与供电验证](ground/verification.md)。Y1 下方不再经过片选和复位线。OSCin 单端输入须复测斜率，慢边沿条件可能降低相噪性能。

采用 [嘉立创 3313 六层叠层](https://jlcpcb.com/impedance) 的建模值，外层参考面相距 0.0994 mm。L1 元件与信号，L2 和 L5 地，L3 控制及 5 V、负电源，L4 电源分区，L6 高速及控制。需按实际板厂确认压合、阻焊和阻抗。第一次和第二次布局分别在 14 个分区及整板运行 36、48 轮参数搜索，随后比较 576 组选脚、192 组电源布局和 132 组收拢方案。搜索 CSV 与 selected.json 保留过程数据，最终位置见 [placement.csv](../design/placement.csv)。

[LMK04828BI](https://www.ti.com/lit/ds/symlink/lmk04828.pdf) 采用 [ASTX-H12](https://abracon.com/Oscillators/ASTX-H12.pdf) 20 MHz TCXO，温稳目标 ±2.5 ppm。规划 PLL2 单环，参考不倍频，R=1、P=3、N=50，VCO1 3 GHz。除 3 开启占空比校正供 DAC，除 12 输出 250 MHz 至母卡。CP2 全长 2.708 mm，LF2 为 1.219 mm，均无过孔。3.2 mA 电荷泵、负极性设置与内部 RC 需与 SPI 配置一致。36 组线性模型交越约 27.2 至 37.0 kHz，相位裕量 83.8° 至 86.6°，未覆盖参考杂散和非线性锁定。母卡需提供 M2C 差分端接，LMK 配置口按只写使用，禁止把不兼容的读回电平送入 FPGA。

[AD9122](https://www.analog.com/media/en/technical-documentation/data-sheets/ad9122.pdf) 规划每通道输入 500 MSPS，16 位总线交替传输 I/Q，500 MHz DCI 双沿、每线 1 Gb/s，2 倍插值至 1 GSPS。C46 和 C47 交叉极性使 1 GHz 采样时钟全程顶层，等效反相 500 ps。两条线要按 DCLK_P 加 DACCLK_N、DCLK_N 加 DACCLK_P 统计。上电需重新定相、验证 FIFO 和数据眼图。第二路电流输出以相反极性接入放大器，偏移二进制可逐位取反，二补码用饱和取负。[时序表](timing.csv) 按 5.95 ps/mm、每孔 10.5 ps 粗估，vs_DCI 仅供数据和 FRAME 参考。ADS 耦合线测试仅覆盖无阻焊直段，不含蛇形耦合、连接器和过孔。

## 模拟输出及电源

每路在 DAC 后用两只 49.9 Ω 对地建立约 99.8 Ω 差分源阻抗，五阶网络的桥接电容依次为 2.2、8.2、4.7 pF，每臂两颗 27 nH。按 [ADI 的差分缓冲思路](https://www.analog.com/en/resources/analog-dialogue/articles/buffering-the-output-of-high-speed-dacs.html) 将 [LMH6702](https://www.ti.com/lit/ds/symlink/lmh6702.pdf) 的输入、反馈和偏置一起计入终端。120/240 Ω 增益网络与 160/62/750 Ω 偏置网络以 E24 为主，外接 50 Ω 负载。低频近似负载侧约 99 Ω 差分，DAC 端源负载并联约 50 Ω。23.4 mA 为仿真工作点，实际需配置满量程并校准直流与幅度。

两路 [LTspice 走线模型](../sim/routed.csv) 在标称焊盘电容下，200 MHz 相对低频均约 −0.010 dB，通带内最低约 −0.071 dB，群延迟起伏均约 186 ps。800 至 1200 MHz 范围内最大相对传输约 −47 dB。41 组集总参数中最差为 −43.35 dB。上述是理想驱动下模拟链路的相对传输。实际还要计入 DAC 零阶保持、插值响应、时钟和器件非线性。两路标称模型的差分转共模电压比峰值约 10%，需复查终端不平衡和 SFDR。无源 ADS 模型只取差模等效，两个端口均为 100 Ω。

12 V 经两颗 [TPS62130](https://www.ti.com/lit/ds/symlink/tps62130.pdf) 产生约 5 V、2.4 V。前者供 [LM27762](https://www.ti.com/lit/ds/symlink/lm27762.pdf) 和两路 3.3 V [TPS7A91](https://www.ti.com/lit/ds/symlink/tps7a91.pdf)，后者供两路 1.8 V。按 0.75 A 数字负载，5 V 直接降至 1.8 V 约耗散 2.40 W，2.4 V 前级则约 0.45 W。串接两路 LDO 只分摊热量。按环境 55 °C、热阻 62.5 °C/W，平均分摊时每路结温仍约 130 °C。预算中的电流是设计假设，未覆盖器件最大电流、热耦合与供电时序。C50、C58 为 0603 35 V 10 µF，另十三颗为 0603 25 V 22 µF。需核实实物料号与 12 V 偏置下有效容量。

本次立创商城页面参考值为 [LMK04828BI](https://item.szlcsc.com/494539.html) 约 111.87 元、[TPS62130](https://item.szlcsc.com/44583.html) 约 3.89 元、[TPS7A91](https://item.szlcsc.com/3086753.html) 约 3.90 元、[10 µF 输入电容](https://item.szlcsc.com/7062585.html) 约 0.178 元。数量阶梯和库存变化会影响价格，尚未形成整板含工艺报价。
