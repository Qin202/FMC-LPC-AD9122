from pathlib import Path
import json
def fmt(x):
    return str(round(float(x),7))
def nums(*xx):return ', '.join('"'+fmt(x)+'"' for x in xx)
class Model:
    def __init__(self,extents,h=.0994,er=4.1,margin=1.5,pad=.035):
        self.hist=[]
        self.h=h
        self.pad=pad
        self.add('Domain and units',f"""ChangeSolverType "HF Frequency Domain"
With Units
.Geometry "mm"
.Frequency "MHz"
.Time "ns"
End With
With Background
.Type "Normal"
.XminSpace "{margin}"
.XmaxSpace "{margin}"
.YminSpace "{margin}"
.YmaxSpace "{margin}"
.ZminSpace "{margin}"
.ZmaxSpace "{margin}"
End With
With Boundary
.Xmin "open"
.Xmax "open"
.Ymin "open"
.Ymax "open"
.Zmin "open"
.Zmax "open"
End With""")
        self.obj('Material','CopperPCB','''.Name "CopperPCB"
.Type "Lossy metal"
.Mue "1"
.Kappa "5.8e7"
.Colour 0.94,0.46,0.12''')
        self.obj('Material','PP3313',f'''.Name "PP3313"
.Type "Normal"
.Epsilon "{er}"
.Mue "1"
.Tand "0.018"
.TandFreq "1000"
.TandGiven "True"
.Colour 0.26,0.60,0.47''')
        self.brick('Reference',*extents,-.0152,0)
        self.brick('Dielectric',*extents,0,h,mat='PP3313')
    def add(self,label,body):self.hist.append([label,body])
    def obj(self,kind,label,body):
        self.add(label,f'With {kind}\n.Reset\n{body}\n.Create\nEnd With')
    def shape(self,name,mat):
        return f'.Name "{name}"\n.Component "board"\n.Material "{mat}"\n'
    def brick(self,name,x0,x1,y0,y1,z0,z1,mat="CopperPCB"):
        self.obj('Brick',name,self.shape(name,mat)+f'.Xrange {nums(x0,x1)}\n.Yrange {nums(y0,y1)}\n.Zrange {nums(z0,z1)}')
    def polygon(self,name,pts,z0=None,z1=None,mat='CopperPCB'):
        z0=self.h if z0 is None else z0
        z1=self.h+self.pad if z1 is None else z1
        self.obj('Extrude',name,self.shape(name,mat)+f'''.Mode "Pointlist"
.Height {nums(z1-z0)}
.Origin {nums(0,0,z0)}
.Uvector "1","0","0"
.Vvector "0","1","0"
.Point {nums(*pts[0])}
'''+ '\n'.join('.LineTo '+nums(*pt) for pt in pts[1:]))
    def cyl(self,name,x,y,rad,z0,z1,ri=0,mat="CopperPCB"):
        self.obj('Cylinder',name,self.shape(name,mat)+f'''.Axis "z"
.OuterRadius {nums(rad)}
.InnerRadius {nums(ri)}
.Xcenter {nums(x)}
.Ycenter {nums(y)}
.Zrange {nums(z0,z1)}
.Segments "0"''')
    def cut(self,target,tool):
        self.add('Bore '+tool,f'Solid.Subtract "board:{target}", "board:{tool}"')
    def via(self,i,x,y,target,r=.15494,plating=.020):
        for obj,z0,z1,rr in [('Reference',-.0152,0,r),('Dielectric',0,self.h,r+plating),(target,self.h,self.h+self.pad,r)]:
            name='Bore'+str(i)+obj
            self.cyl(name,x,y,rr,z0-.01,z1+.01)
            self.cut(obj,name)
        self.cyl('PTH'+str(i),x,y,r+plating,0,self.h,r)
    def face(self,i,x,y,vertical=False,width=.18,step=.006,z0=5):
        # Project two short, identical contact lips into the dielectric.
        dx,dy=(0,width/2) if vertical else (width/2,0)
        a,b=(.028,0) if vertical else (0,.028)
        for label,z,q in [('Lo',0,step),('Hi',self.h-step,self.h)]:
            name=label+str(i)
            self.brick(name,x-dx,x+dx+a,y-dy,y+dy+b,z,q)
            self.add('Insert '+name,f'Solid.Insert "board:Dielectric", "board:{name}"')
        self.add('Face port '+str(i),f'''Pick.PickEdgeFromPoint "board:Lo{i}", {nums(x,y,step)}
Pick.PickEdgeFromPoint "board:Hi{i}", {nums(x,y,self.h-step)}
With DiscreteFacePort
.Reset
.PortNumber "{i}"
.Type "SParameter"
.Impedance "{z0:g}"
.SetP1 "True", {nums(x,y,step)}
.SetP2 "True", {nums(x,y,self.h-step)}
.LocalCoordinates "False"
.InvertDirection "False"
.CenterEdge "True"
.Monitor "False"
.Create
End With''')
    def port(self,i,x,y,z0=0,z1=None):
        if z1 is None:z1=self.h
        self.obj('DiscretePort','Measure '+str(i),f'''.PortNumber "{i}"
.Type "SParameter"
.Impedance "5"
.SetP1 "False", {nums(x,y,z0)}
.SetP2 "False", {nums(x,y,z1)}
.InvertDirection "False"
.LocalCoordinates "False"
.Monitor "True"
.Radius "0"''')
    def setup(self,freq=(100,500,1000),order='Second',adapt=True,tol=.006,minpass=3,maxpass=6):
        if adapt:
            self.add('Adaptive tetrahedra',f'''With MeshAdaption3D
.SetType "HighFrequencyTet"
.MinPasses "{minpass}"
.MaxPasses "{maxpass}"
.MaxDeltaS "{tol}"
.NumberOfDeltaSChecks "1"
End With''')
        self.add('Frequency samples',f'''Solver.FrequencyRange {nums(min(freq),max(freq))}
With FDSolver
.Reset
.SetMethod "Tetrahedral", "Discrete samples only"
.Type "Direct"
.MeshAdaptionTet "{adapt}"
.LowFrequencyStabilization "True"
.OrderTet "{order}"
.AccuracyTet "1e-6"
.Stimulation "All","All"
.AutoNormImpedance "False"
.UseParallelization "True"
.MaxCPUs "8"
.ResetSampleIntervals "all"
'''+'\n'.join('.AddSampleInterval '+nums(f,f,1)+', "Single", "'+str(adapt and f==max(freq))+'"' for f in freq)+'\nEnd With')
    def store(self,path,**kv):
        Path(path).write_text(json.dumps(dict(history=self.hist,**kv),indent=1),encoding='utf8')
if __name__=='__main__':
    import sys
    m=Model([-3,3,-2,2])
    m.polygon('Pin',[(-1.6,-.16),(-.8,-.16),(-.8,-.09),(.65,-.09),(.65,-.6),(1.6,-.6),(1.6,.6),(.65,.6),(.65,.09),(-.8,.09),(-.8,.16),(-1.6,.16)])
    m.via(1,1.05,0,'Pin')
    m.face(1,-1.25,0,True)
    m.face(2,.76,0,True)
    m.setup(maxpass=9)
    m.store(sys.argv[1])
