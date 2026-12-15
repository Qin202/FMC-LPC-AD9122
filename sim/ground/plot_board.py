"""Engineering plots of the actual PCB copper masks. No desktop capture required."""
from pathlib import Path
import sys,csv,json,re
from zipfile import ZipFile
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle
from matplotlib.collections import PatchCollection
from matplotlib.font_manager import FontProperties
import shapely as sh
from shapely.geometry import box,Point,LineString,Polygon
from shapely.plotting import patch_from_polygon
from artwork import artwork,parts,merge,_arc
from extract import drills

def outline(name):
    with ZipFile(name) as z:
        raw=z.read(next(i for i in z.namelist() if i.endswith('.GKO'))).decode()
    vertices=[]
    for k,x,y,i,j,d in re.findall(r'G0([123])X(-?\d+)Y(-?\d+)(?:I(-?\d+)J(-?\d+))?D0([12])\*',raw):
        pt=(float(x)/1e5,float(y)/1e5)
        if d=='2':assert not vertices
        if k=='1':vertices.append(pt)
        else:vertices.extend(_arc(vertices[-1],pt,(float(i)/1e5,float(j)/1e5),1 if k=='3' else -1))
    assert vertices[0]==vertices[-1]
    return Polygon(vertices)

def render(src,directory):
    top=artwork(src,'GTL')
    rear=artwork(src,'GBL')
    silk=artwork(src,'GTO')
    vias=drills(directory/'vias.csv')
    with open(directory/'ground/pins.csv',encoding='utf-8-sig') as stream:
        pins=list(csv.DictReader(stream))
    with open(directory/'drills.csv',encoding='utf-8-sig') as stream:
        holes=[(float(r['x']),float(r['y']),float(r['drill_mm'])) for r in csv.DictReader(stream) if r['type']=='NPTH']
    ground=[Point(x,y) for x,y,n,d,k in vias if n=='GND']
    ground.extend(Point(float(p['x_mm']),float(p['y_mm'])) for p in pins if p['net']=='GND' and int(p['layer'])==1)
    tree=sh.STRtree(ground)
    l1=parts(merge(g for a in top.values() for g in a))
    gnd=[g for g in l1 if len(tree.query(g,predicate='contains'))]
    board=outline(src)
    # Draw in the contact-side view, so the bottom layer is seen through the PCB.
    palette={'front':'#ee7157','bottom':'#587de6','ground':'#2ab8a6','pads':'#ffd587','silk':'#f4f5f2'}
    name=FontProperties(fname='C:/Windows/Fonts/msyh.ttc').get_name()
    plt.rcParams.update({'font.family':name,'axes.unicode_minus':False,'savefig.facecolor':'#0e192b','figure.facecolor':'#0e192b'})
    for dest,title,bounds,span in [
        ('ground/board','FMC-LPC   /   AD9122     ·     六层板外层布线',(-4.3,-12.1,67.3,66.8),10),
        ('高速总线','FMC 至 AD9122    /    数据与时钟',(7,-8,53,31.7),5),
        ('模拟输出','双路模拟输出    /    DAC 至板边 SMA',(13,26.1,50,66.6),5),
        ('电源局部','开关电源、LDO 与 LM27762    /    供电区域',(39.8,5,65.85,52.8),5),
        ('ground/IC','AD9122    /    地引脚与旁路电容',(21,15.9,38.6,35.8),2),
        ('ground/PLL','LMK04828BI    /    时钟和环路滤波器',(3.7,11.4,22,34.8),2)]:
        x,y,u,v=bounds
        width=10 if dest!='电源局部' else 8.5
        height=width*(v-y)/(u-x)
        rect=box(*bounds)
        fig=plt.figure(figsize=(width+.5,height+1.45),dpi=205)
        ax=fig.add_axes([.25/(width+.5),.55/(height+1.45),width/(width+.5),height/(height+1.45)])
        ax.set(xlim=(x,u),ylim=(y,v),aspect='equal')
        ax.set_axis_off()
        def draw(objs,color,z,opacity=1,edge='none',lw=.3):
            items=[patch_from_polygon(g) for g in objs if rect.intersects(g) and not g.is_empty]
            ax.add_collection(PatchCollection(items,facecolor=color,edgecolor=edge,linewidth=lw,alpha=opacity,zorder=z))
        draw([board],'#18283b',0,edge='#a9bac8',lw=.75)
        draw([g for a in rear.values() for g in a],palette['bottom'],1,.92)
        draw(l1,palette['front'],2)
        draw(gnd,palette['ground'],3)
        draw(top['Pad'],palette['pads'],4,.9)
        draw([Point(a,b).buffer(k/2,quad_segs=18) for a,b,n,d,k in vias if n=='GND'],palette['ground'],5)
        draw([Point(a,b).buffer(k/2,quad_segs=18) for a,b,n,d,k in vias if n!='GND'],palette['front'],5)
        draw([Point(a,b).buffer(d/2,quad_segs=16) for a,b,n,d,k in vias],'#080e19',6)
        draw([Point(a,b).buffer(d/2,quad_segs=42) for a,b,d in holes],'#0e192b',7,edge='#b1c2d2')
        draw([g for a in silk.values() for g in a],palette['silk'],8,.75)
        fig.text(.03,1-.32/(height+1.45),title,fontsize=16.5,color='white',weight='bold',va='center')
        for idx,(key,caption) in enumerate([('front','L1 走线'),('ground','L1 地铜与地孔'),('bottom','L6 走线'),('pads','焊盘'),('silk','顶层丝印')]):
            fig.text(.032+idx*.198,1-.674/(height+1.45),'■',color=palette[key],fontsize=12,va='center')
            fig.text(.055+idx*.198,1-.674/(height+1.45),caption,color='#cbd9e4',fontsize=9.6,va='center')
        fig.text(.03,.245/(height+1.45),'器件面视角   ·   嘉立创 Gerber   ·   隐藏内层',color='#bdcfe2',fontsize=10,va='center')
        length=(span/(u-x))*width/(width+.5)
        y0=.23/(height+1.45)
        fig.add_artist(plt.Line2D([.964-length,.964],[y0,y0],color='white',linewidth=1.6,transform=fig.transFigure))
        fig.text(.945-length,y0,str(span)+' mm',ha='right',va='center',color='#cbd9e4',fontsize=9)
        fig.savefig(directory/(dest+'.png'))
        if dest=='ground/board':
            # Keep the uncluttered overview as well as a locator in the same view.
            focus='#ffdf86'
            ax.add_patch(Rectangle((8.95,11.3),5.65,6.99,fill=False,edgecolor=focus,
                                   linewidth=1.5,linestyle=(0,(3,2)),zorder=9))
            ax.plot([6.7,8.8],[14.7,14.7],color=focus,lw=1.3,zorder=10)
            ax.text(2.87,14.7,'Y1 晶振',ha='center',va='center',color='#172537',
                    weight='bold',fontsize=12.5,zorder=11,
                    bbox=dict(boxstyle='round,pad=.28',edgecolor='none',facecolor=focus))
            fig.savefig(directory/'ground/locator.png')
        plt.close(fig)
        print(dest,flush=True)
if __name__=='__main__':render(Path(sys.argv[1]),Path(sys.argv[2]))
