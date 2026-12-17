# IC 到地平面的局部电磁模型

在工程根目录运行。需要 Python 3.10 以上与 NumPy。本机求解用 CST Studio Suite 2026 的自带 Python，需本机可用的授权。CST 工程、求解缓存和机器日志放在已忽略的 local/ground 中。只读归档数据时无需 CST。

## 用归档结果复算

原始布线版本为 4ca72db，接地改动后为 fc886a7，晶振改动后为 9243751。参见[结果、对照组和局限](../../docs/ground/verification.md)。下面的命令只读取已归档的几何、求解器数值和版本化的导出数据。

~~~powershell
python -m pip install numpy scipy "shapely>=2.1" matplotlib
python sim/ground/records.py --show before_DAC after_DAC osc_before_TCXO osc_after_TCXO
python sim/ground/metrics.py --out local/ground/audit
python tests/test_ground.py -v
~~~

预期 88 个模型通过几何哈希、端口、无源性、互易性和网格检查。含双路输出归档在内共 8 项测试应为 OK。metrics.py 重算 returns、loops、mesh、sensitivity 与 terminals 五张表。return_comparison.png 可用 python sim/ground/plot_returns.py 由 docs/ground/loops.csv 重新生成。Windows 图纸使用微软雅黑，其他系统的对比条形图可使用 Noto Sans CJK SC。

results.json.gz 仅带复数 S、网格收敛记录和数值参数，不带厂商工程、机器日志和宏模型。端口顺序由相应几何文件的键顺序确定。读取器会核对换行归一化后的摘要和端口。网格收敛分别检查单脚和回路。对浮置电源的单个开路自阻抗不作工作点解释。

## 复算 AD9122 原板

以下 PowerShell 命令使用独立输出目录。若已有结果，请改用新的目录名。脚本遇到已有工程会拒绝覆盖。

~~~powershell
python -m pip install numpy "shapely>=2.1"
$job = "local/ground/replay01"
python sim/ground/build.py sim/ground/geometry/before_DAC.geo.json sim/ground/geometry/after_DAC.geo.json --dest $job
& 'C:\Program Files\CST Studio Suite 2026\Python\python.exe' -u sim/ground/run_cst.py "$job/before_DAC.json" "$job/after_DAC.json"
python sim/ground/matrix.py "$job/before_DAC" "$job/after_DAC"
~~~

每行数据依次为 50、100、200、500、1000、2000 MHz 的自阻抗模值，单位 Ω。最后一列为 1 GHz 的 Im(Zii)/(2πf)，单位 nH。U1.56 在 1 GHz 约为 5.25 → 0.85 Ω。不同网格、求解器版本与布尔几何内核可能引入小幅差异。

原先的 pre_DAC 仅保留作开发记录。它没有合并内层区域的 0.2032 mm 边界笔画，会高估避空尺寸。正式比较使用 before 和 after，两版均从嘉立创导出的制造图读出所有正片笔画、闪光焊盘和填充区域。artwork.py 只解析本项目使用的格式，无法识别的图元会中止运行。原板对应 4ca72db，after 对应回流改进方案。

## 端口与几何

- 几何单位为 mm。输入包含顶层局部地铜外轮廓及内孔、L2 实际避空轮廓、地孔位置与钻径、激励点。基准为提交 4ca72db 的焊盘和铜皮。顶层依据嘉立创焊盘、走线、实体填充和过孔并集重建，L2 使用同版 Gerber 的实铺区多边形。顶层与避空边界分别以约 6 和 9 µm 的容差简化，再取整到 1 µm。模型含近旁绝缘避空，未放置避空中心的异网金属。
- 第一轮局部提取只从 L1 延伸到 L2。35 µm 顶铜、99.4 µm PP3313、15.2 µm 内铜。介质 Dk 4.1，损耗角正切 0.018。铜电导率 58 MS/m，使用有损金属表面阻抗。把 0.30988 mm 当作孔径，假设 20 µm 孔铜。仅截取到 L2 的桶壁，无阻焊、封装和焊料。开放边界。未建模的电源去耦器件和整板腔体会影响实物结果。
- 正对焊盘下方的 L2 为局部参考。两个 6 µm 高、28 µm 深的接触台形成 180 µm 宽的面端口。提取所有端口复数 S，核对各端口参考阻抗均为 5 Ω。用 Z = 5(I−S)⁻¹(I+S) 换算，其余端口电流为零。该自阻抗受端口宽度和位置影响。只能比较同一端口定义下的板级回路，不能直接当作芯片工作时的地弹电压或整板 PDN 阻抗。
- 采用二阶四面体频域求解，在 2 GHz 进行自适应加密。以最大 |ΔS| < 0.005 为初始目标，检查最后两次自阻抗的相对变化、S 矩阵互易性和无源性。接近短路的被测路径相对 5 Ω 端口会产生大反射。脚本保留 CST 原始提示，不能只凭求解结束判定收敛。
## 独立铜图连通检查与电源面计算

将嘉立创原始 Gerber 压缩包记为 fabcheck.zip。每个版本的工作目录还需保存同版 vias.csv。坐标原点和单位必须与嘉立创 PCB 表一致，禁止 CAM 二次平移。以下命令在仓库根目录运行。

~~~powershell
python -m pip install numpy scipy "shapely>=2.1"
python sim/ground/continuity.py local/ground/hardware/fabcheck.zip docs/vias.csv docs/ground/pins.csv local/ground/audit
python sim/ground/sheet.py local/ground/orig local/ground/hardware local/ground/audit/sheet.csv --pitches 0.05 0.025
~~~

continuity.py 从六层铜并集扣除钻孔，按金属化桶壁跨层连通，逐个核对器件焊盘和导孔的网络。空网络焊盘各自独立检查。power_connections 表保留原有列名，pad_layer_id 为焊盘实际所在层，2 表示板边 SMA 背面地脚。connection 为 link 时，焊盘所在铜岛要经过中间走线才能接入相应电源面，vias_to_zone 计该铜岛的出孔数量。

sheet.py 采用 58 MS/m、15.2 µm 内铜，电源端同组过孔等电位，每次只在一个负载焊环施加 1 A 测试电流。用方格电阻网络估算电源铜面扩散电阻，圆形接触直径 0.37 mm。该值不计桶壁、焊点、顶层并联路径、温升、动态负载及稳压器输出阻抗。内缩 0.10 mm 后检查端子连通性只是窄颈筛查，不能作为最小线宽签核。

六层局部模型在调用 CST 前，把各层导体和过孔组成连通图。若裁剪边界截断去耦地端、电源孔或某个测量回路，则拒绝生成求解任务。

## 从六层几何重建

下面分别重建 U1.44 与 Y1 局部模型。stack_after 的可选区域有 CV4、DV30、DV44、AV56、AV64。改用 stack_before 或 osc_before 即可重建相应基准。TCXO 频点为 20、100、200、500、1000、2000 MHz，DAC 六层模型从 100 MHz 开始。

~~~powershell
$job = "local/ground/replay02"
python sim/ground/stack.py stack_after DV44 --geometry sim/ground/geometry --dest $job
python sim/ground/stack.py osc_after TCXO --geometry sim/ground/geometry --dest $job
& 'C:\Program Files\CST Studio Suite 2026\Python\python.exe' -u sim/ground/run_cst.py "$job/stack_after_DV44.json" "$job/osc_after_TCXO.json"
python sim/ground/matrix.py "$job/stack_after_DV44" "$job/osc_after_TCXO"
~~~

U1.44 在 1 GHz 的模值应约 1.06 Ω。Y1.2 在 20 MHz 应约 0.014 Ω。matrix.py 默认打印对角项，测量回路需使用 metrics.py 中的端口电流组合。例中 Y1.4、C40.1 的开路自阻抗很高，单独取其中之一不能得到去耦回路阻抗。

## 从本版 PCB 提取

在 orig、baseline8、hardware 三个目录中分别准备 4ca72db、fc886a7、9243751 的嘉立创正片 fabcheck.zip，以及对应版本的 docs/vias.csv 和 docs/routes.csv。后两版还要复制各自的 docs/ground/pins.csv 和 design/placement.csv，均放到对应目录根下。使用新的输出目录，不要覆盖已有的仿真记录。原板只需复算铜图和电源面时可跳过 routes.csv。完整设计和工程侧文件应成套保留。

~~~powershell
$out = "local/ground/reextract01"
python sim/ground/extract.py local/ground/orig/fabcheck.zip local/ground/orig/vias.csv before --out $out
python sim/ground/extract.py local/ground/hardware/fabcheck.zip docs/vias.csv after --out $out --baseline before --pinfile docs/ground/pins.csv
python sim/ground/stack.py osc_after TCXO --src local/ground/hardware --dest $out
python sim/ground/osc_layout.py local/ground/baseline8 local/ground/hardware "$out/osc_layout.csv"
python sim/ground/plot_board.py local/ground/hardware/fabcheck.zip docs
~~~

最后一条命令会更新 docs 的铜图，工程中的时钟定位框只加在查看图上。提取脚本按本项目坐标和层名编写。若改变器件、退让边界、板厂格式或端口位置，先更新 probes.json、stack.py 的窗口与端口，检查是否保留了完整供电、地回路和投影区域，再重新求解。

## 25 MHz 参考版

新板的 Y1.1 与电源断开。以当前制造图重建六层局部几何，单独归档到 clock25，保留旧版 20 MHz 数据供对照。下列第一条命令直接使用存档，核对 BOM、分频字段、端口和两档网格。25 MHz 时加密网格的 Y1.2 自阻抗模约 17.54 mΩ，Y1/C40 回路约 81.36 mΩ。后四条命令按需重建求解，需给出一个未使用的输出目录及本机 CST 授权。

~~~powershell
python sim/ground/check_clock25.py
$job = "local/ground/replay25"
python sim/ground/stack.py h25 TCXO --geometry sim/ground/clock25/geometry --dest $job
python sim/ground/stack.py h25 TCXO --geometry sim/ground/clock25/geometry --dest $job --tol 0.0015 --maxpass 11 --suffix _fine
& 'C:\Program Files\CST Studio Suite 2026\Python\python.exe' -u sim/ground/run_cst.py "$job/h25_TCXO.json" "$job/h25_TCXO_fine.json"
~~~

## LTspice 复核

按[主说明](../../README.md)安装 LTspice，准备 ref/LMH6702.lib 后再运行滤波器。晶振测试不需要该商用模型。命令在工程根目录依次执行，会重写对应输出及标称网表。

~~~powershell
python sim/ground/spice.py xo
python sim/ground/spice.py filter
python sim/run.py sim/AD9122_LPF_TCXO.cir sim/AD9122_LPF_EM.cir
~~~

预期 docs/ground/osc_input.csv 有 5 组工作范围内的边沿数据，divider25.csv 有 8 组新旧分压及电源超范围对照，output_check.csv 有 10 组模拟链路数据。后两份网表和同名 plt 用于重现中间条件的交流增量波形及 CH1 增益校准后的幅相图。滤波器的两次固定频点拟合均只用单脚自阻抗，不能替代全波联合仿真。所有数值检查依赖 Python 断言，请保留默认模式。

## 双路输出等长及电磁联合仿真

[分段线长和模型范围](../../docs/channel_match.md)对应 efadab7 的 PCB。IOUT1_P 与 IOUT1_N 已避开 C89 接地焊盘，第一路八端口模型两档网格均已重新求解。其余三处走线未改动，保留原求解记录。outputs 文件夹独立保存本次 4 个局部结构、每个结构两档网格的输入和原始复数 S 参数。以下命令验证 8 组归档结果及铜线长度，无需厂商软件。

~~~powershell
python sim/channel_paths.py
python sim/ground/records.py --directory sim/ground/outputs
python tests/test_design.py Design.test_channel_match -v
python tests/test_ground.py Ground.test_output_delay -v
~~~

在装有 LTspice 和 LMH6702 宏模型的电脑上，按下列顺序可重算通道差。各步骤共用本地仿真工作文件，须依次运行。最后一步画图需要 Matplotlib 和微软雅黑或 Noto Sans CJK SC。

~~~powershell
python sim/routed.py
python sim/ground/spice.py filter
python sim/ground/channel_delay.py --baseline cb1ff2a
python sim/ground/output_em.py
python sim/ground/plot_delay.py
~~~

基线比较读取本地 Git 提交 cb1ff2a 的两份标称走线网表。缺少该提交时省略 `--baseline cb1ff2a`，此时两张 channel_delay 数据表只包含当前版。output_em.py 读取已归档的 50 Ω 局部多端口和 5 Ω 接地提取，重算当前版常规和加密网格结果。通道比较使用 CH2 对调激励极性后的复数电压比。程序将 LTspice 的中间三端口先与原解析传输线拼接，和完整 LTspice 输出比对，再以局部电磁模型替换两端。数据表中的最大群延迟差按八个频点取值。

可用 `python sim/ground/c89_clearance.py 新版制板文件.zip --prior 旧版制板文件.zip` 提取 C89 的 2 脚与最近地孔的铜边净距，输出到 docs/ground/c89_clearance.csv。使用同版焊盘和过孔坐标，仅适用于 C89 与邻近地孔位置未发生移动的版本。

重新求解 CST 时选择新的本地目录，以下示例采用 PowerShell。默认读取归档几何，也可在 output_artwork.py 命令后加 `--gerber 路径` 从本版嘉立创原始制板压缩包重新提取。提取依赖本板焊盘名、器件位置、层定义、坐标和裁剪范围。

~~~powershell
$job = "local/output_em_check"
python sim/ground/output_artwork.py $job
$jobs = Get-ChildItem -LiteralPath $job -File | Where-Object { $_.Name -match '^(io|sma)[12](_fine)?\.json$' } | ForEach-Object { $_.FullName }
& 'C:\Program Files\CST Studio Suite 2026\Python\python.exe' -u sim/ground/run_cst.py @jobs
python sim/ground/records.py --mapping "$job/mapping.json" --directory "$job/archive"
~~~

端口参考阻抗 50 Ω，面端口宽 0.16 mm。模型求解 20、50、80、100、120、150、180、200、220 和 1000 MHz，最后一个频点用于加密。常规及加密网格的最大 |ΔS| 目标分别为 0.0015 和 0.0008，最多 12 轮。原接地建模命令的默认端口阻抗仍为 5 Ω。CST 工程、日志和厂商宏模型只供本机使用。
