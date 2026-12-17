"""Plot time and phase differences at the actual joint-solver samples."""
import csv
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager
import numpy as np

folder = Path(__file__).resolve().parents[2]/'docs'


def points(name):
    with (folder/name).open(encoding='utf-8-sig') as stream:
        values = [r for r in csv.DictReader(stream) if r['case']=='both_em']
    return np.array([[float(r[k]) for r in values] for k in ('MHz','CH2_minus_CH1_ps','phase_deg')])


def plot():
    installed = {f.name for f in font_manager.fontManager.ttflist}
    font = next(k for k in ('Microsoft YaHei','Noto Sans CJK SC','SimHei') if k in installed)
    plt.rcParams.update({'font.family':font,'axes.unicode_minus':False, 'font.size':10})
    dark, gray, teal, grayblue = '#112e47','#50697b','#00796e','#758ba8'
    x,a,p = points('channel_em_fine.csv')
    z,b,q = points('channel_em.csv')
    np.testing.assert_array_equal(x,z)
    fig = plt.figure(figsize=(12.6,5.55),facecolor='white')
    fig.text(.056,.892,'两路输出的群延迟差与相位差',fontsize=20,color=dark,weight='bold')
    fig.text(.057,.824,'AD9122  →  五阶滤波器  →  LMH6702  →  SMA     /     50 Ω 负载     /     CH2 已补偿反相',color=gray,fontsize=11)
    gd_top = max(0.2, np.ceil((max(a.max(), b.max())+.12)*10)/10)
    gd_bottom = min(0.,np.floor(min(a.min(),b.min())*10)/10)
    phase_bottom = min(-.03,np.floor((min(p.min(),q.min())-.01)*100)/100)
    phase_top = max(.005,np.ceil(max(p.max(),q.max())*100)/100)
    panels = [(.078,'群延迟差  /  ps',a,b,(gd_bottom,gd_top),.1),
              (.579,'相位差  /  °',p,q,(phase_bottom,phase_top),.01)]
    for idx,(left,title,y,v,limits,step) in enumerate(panels):
        ax = fig.add_axes([left,.215,.371,.47])
        ax.set(xlim=(12,209),ylim=limits,xticks=[20,50,80,100,120,150,180,200])
        ax.set_yticks(np.arange(limits[0],limits[1]+.0001,step))
        ax.spines[:].set_visible(False)
        ax.tick_params(length=0,pad=8,labelcolor=gray)
        ax.grid(axis='y',color='#dce6ed',lw=.85)
        ax.set_title(title,loc='left',color=dark,pad=10,size=12,weight='bold')
        ax.set_xlabel('频率  /  MHz',color=gray,labelpad=8)
        ax.plot(z,v,color=grayblue,lw=1.5,ls='--',marker='o',markersize=5,
                markerfacecolor='white',label='常规网格')
        ax.plot(x,y,color=teal,lw=2.2,marker='o',markersize=6,label='加密网格')
        if idx==0:
            ax.annotate(f'{a.max():.3f} ps',(x[a.argmax()],a.max()),xytext=(0,12),
                        textcoords='offset points',color=teal,ha='center',weight='bold')
            ax.annotate(f'{a[-1]:.3f} ps',(x[-1],a[-1]),xytext=(-19,-31),
                        textcoords='offset points',color=teal,ha='right',weight='bold',
                        arrowprops={'arrowstyle':'-','lw':.9,'color':teal,'shrinkB':6})
            fig.legend(*ax.get_legend_handles_labels(),frameon=False,ncol=2,loc='upper right',
                       bbox_to_anchor=(.955,.95),labelcolor=dark)
        else:
            ax.annotate(f'{p[-1]:.3f}°',(x[-1],p[-1]),xytext=(-20,-9),
                        textcoords='offset points',color=teal,ha='right',weight='bold')
    fig.text(.055,.042,'差值按 CH2 减 CH1 计算，正的群延迟差表示 CH2 较慢。点为局部 CST 与 LTspice 联合仿真值，连线仅作趋势指引。',color=gray,size=10)
    fig.savefig(folder/'channel_delay.png',dpi=170)
    plt.close(fig)


if __name__=='__main__':
    plot()
