"""Offline regression for the exported design. Run from any directory."""
import csv, json, math, sys, unittest
from pathlib import Path
from itertools import combinations

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"sim"/"ground"))
from trace_geometry import read_traces, trace_length

def rows(path):
    with (ROOT/path).open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))

def board():
    data = []
    for line in (ROOT/"hardware/pcb/PCB1.epcb2").read_text(encoding="utf-8-sig").splitlines():
        if not line.strip():
            continue
        a,b = line.removesuffix("|").split("||", 1)
        a = json.loads(a)
        if not b:
            continue
        b = json.loads(b)
        if a["type"] == "DOCHEAD" and b.get("docType") == "PCB":
            data = []
        data.append((a,b))
    return data

class Design(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.xyz = {r["ref"]: (float(r["x_mm"]),float(r["y_mm"]),int(r["layer"])) for r in rows("design/placement.csv")}
        cls.bom = {r["ref"]:r for r in rows("design/BOM.csv")}
        cls.pads = {(r["ref"],r["pin"]):r["net"] for r in rows("design/pads.csv")}
        cls.pcb = board()

    def test_pinmap(self):
        expected = {}
        for f in (ROOT/"design").glob("*.csv"):
            if f.stem in ("placement","pads","BOM"):
                continue
            for row in rows(f):
                key = row.get("ref","P1"),row["pin"]
                self.assertEqual(expected.setdefault(key,row["net"]),row["net"], key)
                self.assertEqual(self.pads[key],row["net"], key)
        self.assertEqual((len(expected),len(self.pads)),(636,683))
        self.assertFalse([k for k,n in self.pads.items() if n and k not in expected])
        for pin in ("H02","D30","D31"):
            self.assertFalse(self.pads["P1",pin])
        pairs = rows("docs/IO_map.csv")
        self.assertEqual({p["signal"] for p in pairs},{"FRAME","DCI"}|{f"D{i}" for i in range(16)})
        self.assertEqual(len({p["LA"] for p in pairs}),18)
        for p in pairs:
            for side in "PN":
                for ref,col in (("P1","pin_"),("U1","DAC_pin_")):
                    self.assertEqual(self.pads[ref,p[col+side]],p["signal"]+"_"+side)

    def test_geometry(self):
        self.assertEqual(set(self.xyz),set(self.bom))
        self.assertEqual(len(self.xyz),150)
        self.assertEqual({p[2] for p in self.xyz.values()},{1})
        hw = {r["ref"]:(float(r["half_x_mm"]),float(r["half_y_mm"])) for r in rows("docs/outline.csv")}
        qfn = {r for r in self.xyz if r.startswith("U")} - {"U2","U3"}
        for a,b in combinations(self.xyz,2):
            gap = max(abs(self.xyz[a][i]-self.xyz[b][i])-hw[a][i]-hw[b][i] for i in (0,1))
            self.assertGreaterEqual(gap,1 if {a,b}&qfn else .27,(a,b))
        rules = [b["ruleContext"] for a,b in self.pcb if a["type"]=="RULE" and "viaSize" in a["id"]]
        self.assertEqual(len(rules),1)
        for k,x in (("minInner",.30),("minRadius",.45)):
            self.assertAlmostEqual(rules[0][k]*.0508,x,5)
        vias = rows("docs/vias.csv")
        self.assertEqual(len(vias),sum(a["type"]=="VIA" for a,b in self.pcb))
        for v in vias:
            self.assertGreaterEqual(float(v["hole_mm"]),.3)
            self.assertGreaterEqual(float(v["diameter_mm"]),.45)
        stack = rows("docs/stack.csv")
        self.assertEqual(sum(r["type"]=="copper" for r in stack),6)
        self.assertEqual([r["material"] for r in stack[1::2]][::4],["PP 3313"]*2)
        self.assertEqual([self.xyz[j][0] for j in ("J2","J3")],[20,43])

    def test_power(self):
        for r in ("U5","U9","U11","L1","L3"):
            self.assertAlmostEqual(self.xyz[r][0],51.35)
        for r in ("C50","C58"):
            b = self.bom[r]
            self.assertEqual((b["footprint"],b["value"],b["lcsc"]),("C0603","10uF","C6119879"))
        caps = [b for b in self.bom.values() if b["value"]=="22uF"]
        self.assertEqual(len(caps),13)
        self.assertTrue(all((b["footprint"],b["lcsc"])==("C0603","C20415845") for b in caps))
        self.assertEqual(sum(a["type"]=="FILL" and b["layerId"]==1 for a,b in self.pcb),38)
        self.assertEqual({b["netName"] for a,b in self.pcb if a["type"]=="POUR" and b["layerId"]==17},{"VIN_12V","B2V4","B5V0","ANA_3V3","DIG_1V8","PLL_3V3","CLK_1V8","VCC_A"})
        linked = {}
        for r in rows("docs/power_connections.csv"):
            self.assertGreater(int(r["vias_to_zone"]),0)
            for k in r["pins_on_top_copper"].split():
                linked[k]=r["net"]
                self.assertEqual(self.pads[tuple(k.split("."))],r["net"])
        for k in "P1.C35 P1.C37 U6.10 U8.10 U5.3 U9.9 U11.9 U5.13 U9.11 U11.11".split():
            self.assertIn(k,linked)
        power = rows("sim/power_budget.csv")
        self.assertLess(max(float(r["Tj_est_C_at_55C"]) for r in power if r["rail"]!="single_buck_DIG"),100)
        self.assertGreater(min(float(r["W_load_loss"]) for r in power if r["rail"]=="single_buck_DIG"),2)

    def test_buck_inductors(self):
        part = "FTC404020S2R2MGCA"
        original = "XFL4020-222MEB"
        pins = {(p["ref"], p["pin"]): p for p in rows("docs/ground/pins.csv")}
        results = rows("sim/buck_lc.csv")
        by_case = {(r["ref"], r["case"], r["mpn"]): r for r in results}
        self.assertEqual(len(results), 12)
        self.assertEqual(len(by_case), len(results))
        for ref, ic, sw, rail in [("L1", "U6", "SW6", "B5V0"), ("L3", "U8", "SW8", "B2V4")]:
            b = self.bom[ref]
            self.assertEqual((b["mpn"], b["lcsc"], b["value"], b["footprint"]),
                             (part, "C39676070", "2.2uH", "IND-SMD_L4.1-W4.1_FTC404020S"))
            for pin, net in (("1", sw), ("2", rail)):
                self.assertEqual(self.pads[ref, pin], net)
                self.assertEqual(pins[ref, pin]["net"], net)
            self.assertEqual(self.pads[ic, "7"], "GND")
            self.assertEqual(self.pads[ic, "14"], rail)
            # Half-widths of the actual 61 mil inductor and 33.5 mil IC lands.
            left = min(float(pins[ic, p]["x_mm"]) for p in "123") - 33.5*.0254/2
            right = float(pins[ref, "1"]["x_mm"]) + 61*.0254/2
            self.assertGreaterEqual(left - right, 1.0)
            for case in ("budget", "low_LC", "3A_screen"):
                new, old = (by_case[ref, case, name] for name in (part, original))
                for column in ("vin_V", "target_V", "load_A", "MHz", "uH", "Ceff_uF", "ESR_mohm"):
                    self.assertEqual(new[column], old[column])
                self.assertEqual(float(new["DCR_mohm"]), 36.)
                self.assertGreater(float(new["Imin_A"]), 0)
                self.assertAlmostEqual(float(new["DCR_loss_mW"]), 36*float(new["Irms_A"])**2, places=3)
                self.assertLess(abs(float(new["Vavg_V"])-float(new["target_V"])), .002)
                # Typical 25 C part data, not guaranteed hot limits.
                self.assertLess(1.2*float(new["Ipeak_A"]), 9.5)
                self.assertLess(float(new["Irms_A"]), 5.5)
                self.assertAlmostEqual(float(new["Ipeak_x1.2_A"]), 1.2*float(new["Ipeak_A"]), places=5)
                if case != "3A_screen":
                    self.assertLess(float(new["Ipeak_A"]), 3.6)
                self.assertLess(abs(float(new["ripple_mVpp"])-float(old["ripple_mVpp"])), .1)

    def test_filter(self):
        for i in range(2):
            self.assertEqual([self.bom[f"C{120+3*i+j}"]["value"] for j in (0,2,1)],["2.2pF","8.2pF","4.7pF"])
            self.assertEqual([self.bom[f"R{10+10*i+j}"]["value"] for j in range(10)],[str(x)+"Ω" for x in (49.9,49.9,120,120,240,240,49.9,160,62,750)])
        self.assertTrue(all(self.bom[f"L{k}"]["lcsc"]=="C98057" for k in range(4,12)))
        cases = rows("sim/corners.csv")
        routed = rows("sim/routed.csv")
        self.assertEqual((len(cases),len(routed)),(41,6))
        for r in cases+routed:
            self.assertLess(float(r["ripple_ns"]),.21)
            self.assertLess(float(r["worst_image_dB"]),-43)
            self.assertLess(float(r["residual_deg"]),1.5)
        ads = rows("sim/ADS_100.csv")
        self.assertEqual(len(ads),1200)
        self.assertLess(max(float(r[k]) for r in ads[:200] for k in ("S11_dB","S22_dB")),-15)
        self.assertLess(float(ads[799]["S21_dB"]),-36)

    def test_loops(self):
        lengths = {}
        for r in read_traces(ROOT/"docs"):
            n = r["net"]
            lengths[n] = lengths.get(n,0)+trace_length(r)
        for k,x in (("CP2",2.708),("LF2",1.219),("FLY_P",2.096),("FLY_N",2.096)):
            self.assertAlmostEqual(lengths[k],x,2)
        for v in rows("docs/vias.csv"):
            self.assertFalse(v["net"].startswith(("CP2","LF2","FLY_","IOUT","MID","LPF","CH1_","CH2_")))
        data = rows("sim/pll_margin.csv")
        self.assertEqual(len(data),36)
        self.assertGreater(min(float(r["PM_deg"]) for r in data),60)


    def test_mechanical(self):
        # The keyed tab is locked separately on the document layer. Check its own corners.
        tab, = [b for a,b in self.pcb if a['type']=='FILL' and b.get('layerId')==13 and b.get('locked')]
        x0,y0,_ = self.xyz['P1']
        x0,y0 = x0/.0254,y0/.0254
        plug, = [b for a,b in self.pcb if a['type']=='COMPONENT' and abs(b['x']-x0)<.01 and abs(b['y']-y0)<.01]
        self.assertTrue(plug['locked'])
        self.assertEqual(plug['angle'],180)
        points = [v*.0254 for v in tab['path'][0] if isinstance(v,(int,float))]
        x,y=points[::2],points[1::2]
        self.assertAlmostEqual(min(x),31.50-55.78/2-.89,2)
        self.assertAlmostEqual(max(x)-min(x),.89,2)
        self.assertAlmostEqual(max(y)-min(y),1.524,3)
        self.assertGreater(math.hypot(min(x),max(y)),2.9)
        zones=[b for a,b in self.pcb if a['type']=='REGION' and b.get('regionType')=='PROHIBIT']
        self.assertEqual(len(zones),2)
        for region in zones:
            self.assertIn('COMPONENT',region['prohibitType'])
            q=region['path'][0]
            self.assertAlmostEqual((q[0]-q[4])*.0127,2.9,4)

    def test_bus(self):
        from collections import Counter
        lengths=Counter()
        traces=read_traces(ROOT/'docs')
        for r in traces:
            lengths[r['net']]+=trace_length(r)
        curvenets={r['net'] for r in traces if 'angle_deg' in r}
        group=[]
        counts=Counter(r['net'] for r in rows('docs/vias.csv'))
        for row in rows('docs/IO_map.csv'):
            n=row['signal']
            p,m=n+'_P',n+'_N'
            self.assertTrue({p,m} <= curvenets)
            for net in (p,m):
                self.assertLess(abs(lengths[net]-34),.0005,net)
                group.append(lengths[net])
            self.assertLess(abs(lengths[p]-lengths[m]),.001,n)
            self.assertEqual(counts[p],counts[m])
        self.assertEqual(len(group),36)
        self.assertLess(max(group)-min(group),.001)
        for prefix in ('M2C','DCLK','DACCLK','OSC','IOUT1','IOUT2'):
            self.assertTrue({prefix+'_P',prefix+'_N'} <= curvenets)
            self.assertLess(abs(lengths[prefix+'_P']-lengths[prefix+'_N']),.001,prefix)
        self.assertEqual(self.pads['C46','2'],'DACCLK_N')
        self.assertEqual(self.pads['C47','2'],'DACCLK_P')
        self.assertLess(abs(lengths['DCLK_P']+lengths['DACCLK_N']-lengths['DCLK_N']-lengths['DACCLK_P']),.001)
        coupon=rows('sim/pair.csv')
        self.assertEqual(len(coupon),500)
        self.assertTrue(95<float(coupon[99]['Zdiff_real_ohm'])<105)
        self.assertLess(max(float(r['Sdd11_dB']) for r in coupon),-25)


    def test_rounded_paths(self):
        """Check the exported sweeps and the two real analog signal paths, excluding tee branches."""
        from collections import Counter
        from itertools import chain
        arcs=rows('docs/arcs.csv')
        def key(n,l,x,y,u,v,w,a):
            return (n,int(l),*(round(s,8) for s in (x,y,u,v)),round(w,5),round(a,4))
        native=Counter(key(t['netName'],t['layerId'],*(t[k]*.0254 for k in
                       ('startX','startY','endX','endY','width')),t['angle'])
                       for h,t in self.pcb if h['type']=='ARC')
        exported=Counter(key(t['net'],t['layer'],*(float(t[k]) for k in
                         ('x1','y1','x2','y2','width_mm','angle_deg'))) for t in arcs)
        self.assertTrue(arcs)
        self.assertEqual(native,exported)
        lengths=Counter()
        for t in chain(rows('docs/routes.csv'),arcs):
            n=t['net']
            if n.startswith(('MID','LPF','CH')):
                if abs(float(t['x2'])-float(t['x1']))>.0001 or float(t['width_mm'])<.169:
                    continue
            lengths[n]+=trace_length(t)
        for a,b in [('L8','L10'),('L9','L11'),('L4','L6'),('L5','L7')]:
            self.assertEqual(self.pads[a,'2'],self.pads[b,'1'])
        for ch,paths in ((1,((5,7,13,3),(4,6,12,4))),(2,((8,10,22,4),(9,11,23,3)))):
            totals=[]
            for sign,(a,b,r,pin) in zip('PN',paths):
                self.assertEqual(self.pads[f'L{a}','1'],f'IOUT{ch}_{sign}')
                self.assertEqual(self.pads[f'L{b}','2'],self.pads[f'R{r}','1'])
                self.assertEqual(self.pads[f'R{r}','2'],self.pads[f'U{ch+1}',str(pin)])
                nets=[self.pads[f'L{a}','1'],self.pads[f'L{a}','2'],self.pads[f'L{b}','2'],self.pads[f'R{r}','2']]
                self.assertTrue(all(lengths[n]>1 for n in nets))
                totals.append(sum(lengths[n] for n in nets))
            self.assertLess(abs(totals[0]-totals[1]),.001)

    def test_fab_snapshot(self):
        import hashlib
        from collections import Counter
        check=json.loads((ROOT/'docs/pcb_check.json').read_text())
        src=(ROOT/'hardware/pcb/PCB1.epcb2').read_bytes().replace(b'\r\n',b'\n')
        self.assertEqual(hashlib.sha256(src).hexdigest(),check['pcb_lf_sha256'],'PCB changed. Repeat the EDA checks and refresh the exports.')
        self.assertEqual(check['reported_violations'],[])
        self.assertEqual(check['reopened_violations'],[])
        self.assertEqual(check['ratlines'],0)
        self.assertEqual(len(check['regions']),12)
        self.assertTrue(all(count==1 for _,_,count in check['regions']))
        holes=rows('docs/drills.csv')
        self.assertEqual(Counter((r['type'],float(r['drill_mm'])) for r in holes),{('NPTH',1.27):2,('NPTH',2.7):4,('PTH',.30988):361})
        xy=lambda x,y:(round(float(x),4),round(float(y),4))
        self.assertEqual(Counter(xy(r['x'],r['y']) for r in holes if r['type']=='PTH'),Counter(xy(r['x_mm'],r['y_mm']) for r in rows('docs/vias.csv')))
        mech=json.loads((ROOT/'design/mech.json').read_text())
        for diameter,location in [(1.27,'pegs'),(2.7,'holes')]:
            self.assertEqual({xy(r['x'],r['y']) for r in holes if float(r['drill_mm'])==diameter},{xy(*point) for point in mech[location]})

    def test_channel_match(self):
        """Rebuild the four active paths and reject extra copper in the matched sections."""
        from collections import Counter
        sys.path.insert(0,str(ROOT/'sim'))
        from channel_paths import measure, FIELDS
        source=read_traces(ROOT/'docs')
        data=measure()
        self.assertEqual([dict(zip(FIELDS,map(str,r))) for r in data], rows('docs/channel_paths.csv'))
        paths={(r[0],r[1]):dict(zip(FIELDS,r)) for r in data}
        self.assertEqual(set(paths),{(c,p) for c in (1,2) for p in ('+','-')})
        for k,goal in [('dac_to_l_mm',12.),('dac_to_amp_mm',19.584),('amp_to_r_mm',2.166),
                       ('r_to_sma_mm',13.),('amp_to_sma_mm',15.166),('total_mm',34.750)]:
            values=[p[k] for p in paths.values()]
            self.assertLess(max(values)-min(values),.001,k)
            self.assertLess(max(abs(v-goal) for v in values),.0005,k)
        for side in '+-':
            self.assertLess(abs(paths[1,side]['dac_to_shunt_mm']-paths[2,side]['dac_to_shunt_mm']),.001)
        groups=json.loads((ROOT/'docs/pcb_check.json').read_text())['equal_length_groups']
        for tag, nets, target in [('DAC_TO_L_XY_12mm',['IOUT1_N','IOUT1_P','IOUT2_N','IOUT2_P'],12.),
                                  ('R_TO_SMA_XY_13mm',['CH1_OUT','CH2_OUT'],13.)]:
            self.assertEqual(groups[tag],nets)
            for n in nets:
                traces=[t for t in source if t['net']==n]
                self.assertTrue(any('angle_deg' in t for t in traces))
                self.assertTrue(all(t['layer']=='1' and float(t['width_mm'])==.17 for t in traces))
                self.assertLess(abs(sum(map(trace_length,traces))-target),.0005)
                original=Counter(tuple(round(t[k]*.0254,8) for k in ('startX','startY','endX','endY'))
                                 for h,t in self.pcb if h['type']=='LINE' and t.get('netName')==n)
                table=Counter(tuple(float(t[k]) for k in ('x1','y1','x2','y2'))
                              for t in traces if 'angle_deg' not in t)
                self.assertEqual(original,table,n)
        cases={r['case']:r for r in rows('docs/channel_delay.csv')}
        self.assertLess(float(cases['matched']['max_abs_skew_ps']),.15)
        self.assertLess(float(cases['matched']['max_abs_phase_deg']),.01)

if __name__=='__main__':
    unittest.main()
