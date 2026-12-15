# IC 到地平面的局部电磁模型

在工程根目录运行。需要 Python 3.10 以上与 NumPy。本机求解用 CST Studio Suite 2026 的自带 Python，需本机可用的授权。CST 工程、求解缓存和机器日志放在已忽略的 local/ground 中。只读归档数据时无需 CST。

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
