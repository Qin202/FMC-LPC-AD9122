; bare microstrip sensitivity coupon
Port:src p 0 Num=1 Z=50 Ohm
Port:load q 0 Num=2 Z=50 Ohm
model board MSUB H=0.0994 mm Er=4.1 Mur=1 Cond=5.8E7 Hu=1.0e+30 mm T=0.035 mm TanD=0.018 Rough=0 mm
MLIN:line p q Subst="board" W=0.17 mm L=12 mm
SweepPlan:freqs Start=1 MHz Stop=5000 MHz Step=1 MHz
S_Param:SP1 SweepPlan="freqs" CalcS=yes

