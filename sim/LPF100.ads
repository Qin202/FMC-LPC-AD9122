; 100 ohm differential equivalent, ports at DAC and LMH networks
Port:src p 0 Num=1 Z=100 Ohm
Port:load q 0 Num=2 Z=100 Ohm
C:C1 p 0 C=3.90 pF
R:R1 p a R=0.36 Ohm
L:L1 a m L=54 nH
C:Cs1 p m C=0.06 pF
C:C2 m 0 C=8.40 pF
R:R2 m b R=0.36 Ohm
L:L2 b q L=54 nH
C:Cs2 m q C=0.06 pF
C:C3 q 0 C=4.90 pF
SweepPlan:freqs Start=1 MHz Stop=1200 MHz Step=1 MHz
S_Param:SP1 SweepPlan="freqs" CalcS=yes
