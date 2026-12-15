"""Render local six-layer A/B results from the published CST table."""
from pathlib import Path
import csv
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.font_manager import FontProperties
from matplotlib.patches import Patch

directory=Path(__file__).resolve().parents[2]/"docs"/"ground"
text="#132c46"
muted="#51677d"
before="#a5b7ca"
after="#007b73"

def chart():
    font=Path("C:/Windows/Fonts/msyh.ttc")
    plt.rcParams.update({"font.family":FontProperties(fname=str(font)).get_name() if font.exists() else "Noto Sans CJK SC",
                         "axes.unicode_minus":False,"font.size":11})
    with (directory/"loops.csv").open(encoding="utf-8-sig") as f:
        data={(r["probe"],int(r["MHz"])):r for r in csv.DictReader(f)}
    fig=plt.figure(figsize=(12,6.85),dpi=175)
    fig.text(.055,.932,"AD9122 与 TCXO 的局部回流阻抗",fontsize=21,weight="bold",color=text)
    fig.text(.055,.881,"CST 六层局部模型    /    同一测量定义下的阻抗模值    /    频率与量纲分列",color=muted,fontsize=11)
    fig.legend(handles=[Patch(color=before,label="调整前"),Patch(color=after,label="调整后")],
               loc="upper right",bbox_to_anchor=(.957,.972),frameon=False,ncol=2,labelcolor=text)
    def bars(ax,series,title,limit,step,scale=1):
        ax.set_title(title,loc="left",color=text,pad=16,weight="bold",fontsize=13)
        pos=np.arange(len(series))
        ax.spines[:].set_visible(False)
        ax.tick_params(axis="both",length=0,pad=8,labelcolor=muted,labelsize=10)
        ax.set_yticks(pos,[k[0] for k in series],color=text)
        ax.set_xticks(np.arange(0,limit+.001,step))
        ax.set(xlim=(0,limit),ylim=(len(series)-.5,-.5))
        ax.set_axisbelow(True)
        ax.grid(axis="x",color="#e3eaf0")
        for m,offset,color in [("before",-.172,before),("after",.172,after)]:
            mag=[float(data[probe,f]["abs_"+m+"_ohm"])*scale for name,probe,f in series]
            ax.barh(pos+offset,mag,height=.278,color=color)
            for i,v in enumerate(mag):
                ax.text(v+limit*.016,i+offset,f"{v:.2f}" if scale==1 else f"{v:.1f}",va="center",
                        fontsize=10.1,color=muted if m=="before" else after,weight="normal" if m=="before" else "bold")
    bars(fig.add_axes([.102,.175,.36,.59]),[(str(i),f"U1.{i}",1000) for i in [4,30,44,56,61,64]],
         "U1 地脚至 L2   ·   1 GHz   /   Ω",6.4,1)
    bars(fig.add_axes([.629,.542,.31,.223]),[("Y1 地脚","Y1.2",20),("Y1 与 C40","Y1/C40",20)],
         "晶振地脚与去耦回路   ·   20 MHz   /   mΩ",90,20,1000)
    bars(fig.add_axes([.629,.175,.31,.223]),[("U1.29 与 C82","U1.29-30/C82",1000),("U1.57 与 C92","U1.57-56/C92",1000)],
         "DAC 去耦回路示例   ·   1 GHz   /   Ω",14.5,3)
    fig.text(.055,.052,"DAC 以 4ca72db 为基准，晶振以 fc886a7 为基准。模型不含芯片内部、焊料和电容本体。",fontsize=10.7,color=muted)
    fig.savefig(directory/"return_comparison.png")
    plt.close(fig)

if __name__=="__main__":
    chart()
