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
        self.assertEqual((len(copper),len(pins),len(by_net.pop(""))),(118,683,89))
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

    def test_circuit_screens(self):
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
