; 100 ohm nominal differential microstrip line coupon, board outer layers, no soldermask
Port:p1 a 0 Num=1 Z=50 Ohm
Port:p2 b 0 Num=2 Z=50 Ohm
Port:p3 c 0 Num=3 Z=50 Ohm
Port:p4 d 0 Num=4 Z=50 Ohm
model board MSUB H=0.0994 mm Er=4.1 Mur=1 Cond=5.8E7 Hu=1.0e+30 mm T=0.035 mm TanD=0.018 Rough=0 mm
MCLIN:pair a b c d Subst="board" W=0.15 mm S=0.21 mm L=30 mm
SweepPlan:freqs Start=10 MHz Stop=5000 MHz Step=10 MHz
S_Param:SP1 SweepPlan="freqs" CalcS=yes
