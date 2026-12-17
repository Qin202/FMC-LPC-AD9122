"""Offline regression of the local electromagnetic extractions and circuit checks."""
import csv
import json
import math
import sys
import unittest
from collections import Counter, defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory
from shutil import copyfile

ROOT = Path(__file__).resolve().parents[1]
DOC = ROOT/"docs"/"ground"
SIM = ROOT/"sim"/"ground"
sys.path.insert(0, str(SIM))
import metrics
import osc_layout
from records import read
from stack import check_paths

def rows(file):
    with file.open(encoding="utf-8-sig",newline="") as stream:
        return list(csv.DictReader(stream))

class Ground(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.models=read()
        cls.points=list(metrics.measurements(cls.models))

    def test_archive(self):
        """Reconstruct complex S to Z, check convergence and compare each CSV value."""
        self.assertEqual(len(self.models),88)
        with TemporaryDirectory() as td:
            out=Path(td)
            metrics.tables(out,self.models)
            for name in ("returns","loops","mesh","sensitivity","terminals"):
                a,b=[rows(base/(name+".csv")) for base in (out,DOC)]
                self.assertEqual(len(a),len(b))
                for i,(new,old) in enumerate(zip(a,b),2):
                    self.assertEqual(new.keys(),old.keys())
                    for key,value in new.items():
                        if value==old[key]:
                            continue
                        # Small residuals such as |Sij-Sji| vary with the BLAS build.
                        self.assertTrue(math.isclose(float(value),float(old[key]),abs_tol=1e-9,rel_tol=2e-6),
                                        (name,i,key,value,old[key]))
        for m in self.models.values():
            self.assertLess(m.delta,m.job["target_deltaS"])
        self.assertLess(max(float(r["max_reported_dZ_pct"]) for r in rows(DOC/"mesh.csv")),1)

    def test_local_return(self):
        pts=[r for r in self.points if r[2]==1000 and not r[0].startswith(("stack_","osc_"))]
        self.assertEqual(len(pts),123)
        self.assertEqual(sum(r[9]>5 for r in pts),114)
        self.assertTrue(all(r[9]>-1 for r in pts))
        self.assertLess(max(r[8] for r in pts),1.38)
        six=[r for r in rows(DOC/"sensitivity.csv") if r["MHz"]=="1000"]
        self.assertEqual(len(six),24)
        self.assertGreater(min(float(r["reduction_pct"]) for r in six),65)

    def test_full_stack(self):
        windows=list((SIM/"geometry").glob("*.stack.json"))
        self.assertEqual(len(windows),12)
        for file in windows:
            with self.subTest(window=file.stem):
                data=json.loads(file.read_bytes())
                self.assertEqual(len(data["bodies"]),6)
                check_paths(data)
        ss=[r for r in self.points if r[0].startswith("stack_") and r[2]==1000]
        self.assertEqual(sum("/" in row[1] for row in ss),4)
        self.assertEqual(len(ss),10)
        for r in ss:
            self.assertGreater(r[9],30 if "/" in r[1] else 65)
        tcxo,=[r for r in self.points if r[1]=="Y1/C40" and r[2]==20]
        self.assertGreater(tcxo[9],14)
        self.assertLess(tcxo[8],.067)

    def test_clock_geometry(self):
        with TemporaryDirectory() as td:
            for src in (DOC/"pins.csv",ROOT/"docs"/"routes.csv",ROOT/"docs"/"arcs.csv",ROOT/"docs"/"vias.csv",ROOT/"design"/"placement.csv"):
                copyfile(src,Path(td)/src.name)
            geom=osc_layout.measure(Path(td))
        checked={r["metric"]:float(r["after"]) for r in rows(DOC/"osc_layout.csv")}
        for key,value in geom.items():
            self.assertAlmostEqual(value,checked[key],places=6,msg=key)
        self.assertEqual(geom["Y1_local_via_count"],2)
        self.assertLess(geom["C40_to_Y1_via_spacing_mm"],2.5)
        self.assertLess(geom["path_pad_x_spread_mm"],.003)
        self.assertLess(geom["R41_branch_mm"],.91)
        self.assertLess(geom["CP2_total_mm"],2.71)
        self.assertLess(geom["LF2_total_mm"],1.22)
        for signal in ("PLL_CS_N","PLL_RST"):
            self.assertEqual(geom[signal+"_under_Y1_mm2"],0)
        self.assertGreater(checked["M2C_N_local_L5_edge_clearance_mm"],1.3)

    def test_copper_report(self):
        copper=rows(DOC/"copper_nets.csv")
        pins=rows(DOC/"pins.csv")
        vias=Counter(v["net"] for v in rows(ROOT/"docs"/"vias.csv"))
        by_net=defaultdict(list)
        for pin in pins:
            by_net[pin["net"]].append(pin["ref"]+"."+pin["pin"])
        isolated=by_net.pop("")
        self.assertEqual((len(copper),len(pins),len(isolated)),(118,683,90))
        self.assertIn("Y1.1",isolated)
        self.assertNotIn("Y1.1",by_net["PLL_3V3"])
        self.assertIn("Y1.4",by_net["PLL_3V3"])
        self.assertEqual((sum(vias.values()),vias["GND"]),(361,229))
        self.assertEqual({r["net"] for r in copper},set(by_net))
        for row in copper:
            net=row["net"]
            self.assertEqual(sorted(by_net[net]),row["pads"].split(),net)
            self.assertEqual(len(by_net[net]),int(row["pad_count"]))
            self.assertEqual(vias[net],int(row["via_count"]))
        layers=rows(DOC/"reopen.csv")
        self.assertEqual({r["file"] for r in layers},{"GTL","G1","G2","G3","G4","GBL"})
        for r in layers:
            self.assertEqual(float(r["second_export_diff_mm2"]),0)
            self.assertLess(float(r["reopened_diff_mm2"]),.00002)

    def test_planes(self):
        cases=rows(DOC/"sheet.csv")
        self.assertEqual(len(cases),44)
        self.assertTrue(all(float(r["erosion_ok"])==1 for r in cases))
        self.assertLess(max(float(r["change_mOhm"]) for r in cases),.28)
        for net in ("B2V4","B5V0"):
            old,new=[max(float(r[tag+"_0.025mm_mOhm"]) for r in cases if r["net"]==net) for tag in ("old","new")]
            self.assertLess(new,old)

    def test_output_delay(self):
        """Verify both mesh settings, electrical port order and signed phase differences."""
        import numpy as np
        from shapely.geometry import Point, LineString, box
        from trace_geometry import read_traces, points
        from output_em import PORTS
        # Guard the C89 detour separately from the net-length and S-parameter checks.
        legs=[LineString(points(t,step_deg=.25)) for t in read_traces(DOC.parent)
              if t["net"]=="IOUT1_P" and t["layer"]=="1"]
        actual={r["target"]:float(r["gap_mm"]) for r in rows(DOC/"c89_clearance.csv")
                if r["revision"]=="after"}
        for target, obj, radius, limit in [
              ("C89.2",box(23.65,35.15,24.55,35.95),0.,.80),
              ("C89_GND_via",Point(24.1,36.4),.52324/2,.55)]:
            estimate=min(line.distance(obj) for line in legs)-.17/2-radius
            self.assertGreater(actual[target],limit)
            self.assertAlmostEqual(actual[target],estimate,delta=.001)
        cases=read(SIM/'outputs')
        self.assertEqual(len(cases),8)
        estimates=[]
        for suf,limit in [('',.0015),('_fine',.0008)]:
            mesh=rows(DOC.parent/('channel_mesh'+suf+'.csv'))
            self.assertEqual(len(mesh),4)
            for row in mesh:
                r=cases[row['case']+suf]
                self.assertEqual(r.job['Z0'],50)
                self.assertLess(r.delta,limit)
                self.assertAlmostEqual(r.delta,float(row['max_delta_s']),10)
                self.assertEqual(int(r.cells),int(row['cells']))
                self.assertLess(float(row['line_model_complex_relative_error']),2e-5)
            for ch in (1,2):
                ports=cases[f'io{ch}'+suf].ports+cases[f'sma{ch}'+suf].ports
                self.assertEqual(ports,PORTS[ch].split())
            result=rows(DOC.parent/('channel_em'+suf+'.csv'))
            d=[r for r in result if r['case']=='both_em']
            freqs=np.array([int(r['MHz']) for r in d])
            np.testing.assert_array_equal(freqs,[20,50,80,100,120,150,180,200])
            def phasor(ch):
                return np.array([complex(float(r[f'CH{ch}_real']),float(r[f'CH{ch}_imag'])) for r in d])
            phase=np.unwrap(np.angle(phasor(2)/phasor(1)))
            np.testing.assert_allclose(np.degrees(phase),[float(r['phase_deg']) for r in d],atol=1e-6)
            skew=np.array([float(r['CH2_minus_CH1_ps']) for r in d])
            estimate=-np.gradient(phase,2*np.pi*freqs*1e6,edge_order=2)*1e12
            # The final derivative also uses a 220 MHz sample outside the display band.
            np.testing.assert_allclose(estimate[:-1],skew[:-1],atol=1e-4)
            self.assertLess(max(abs(skew)),1.)
            self.assertLess(max(abs(np.degrees(phase))),.06)
            estimates.append(skew)
        self.assertLess(max(abs(estimates[0]-estimates[1])),.15)

    def test_circuit_screens(self):
        import check_clock25
        self.assertEqual(check_clock25.plan(),3000)
        new_points=check_clock25.evaluate()
        self.assertEqual(len(new_points),16)
        stored=rows(DOC/"clock25.csv")
        self.assertEqual(len(stored),len(new_points))
        for actual,record in zip(new_points,stored):
            self.assertEqual(actual[0],record["case"])
            self.assertEqual(actual[1],int(record["MHz"]))
            self.assertAlmostEqual(actual[5],float(record["loop_abs_mOhm"]),5)
        self.assertEqual({p["pin"]:p["net"] for p in rows(DOC/"pins.csv") if p["ref"]=="Y1"},
                         {"1":"","2":"GND","3":"XO","4":"PLL_3V3"})
        divider=rows(DOC/"divider25.csv")
        self.assertEqual(len(divider),8)
        slow={r["R40_ohm"]:float(r["rise20_80_V_ns"]) for r in divider if r["corner"]=="low"}
        self.assertLess(slow["330"],.15)
        self.assertGreater(slow["470"],.15)
        clock=rows(DOC/"osc_input.csv")
        self.assertEqual(len(clock),5)
        for row in clock:
            self.assertTrue(.2<float(row["Vpp"])<2.4)
            self.assertGreater(min(float(row[k]) for k in ("rise20_80_V_ns","fall20_80_V_ns")),.15)
        output=[r for r in rows(DOC/"output_check.csv") if r["return_model"]=="after"]
        self.assertEqual({(r["channel"],r["ref_MHz"]) for r in output},
                         {(ch,f) for ch in ("1","2") for f in ("200","1000")})
        for row in output:
            self.assertLess(abs(float(row["scaled_200_Vpp"])-1),.005)
            self.assertLess(float(row["ripple_ns"]),.20)
            self.assertLess(float(row["worst_image_dB"]),-46)
            self.assertLess(float(row["residual_deg"]),1.5)

if __name__=="__main__":
    unittest.main()
