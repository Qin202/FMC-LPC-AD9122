"""Compare L1/L3 in fixed-frequency CCM using LTspice. No vendor models needed."""
import csv
import os
import re
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
EXE = os.environ.get("LTSPICE", r"C:\Program Files\ADI\LTspice\LTspice.exe")
RAILS = [("L1", .8*(1+43/8.2), .65), ("L3", .8*(1+20/10), .90)]
PARTS = [("XFL4020-222MEB", .0235), ("FTC404020S2R2MGCA", .036)]
COLUMNS = ("ref case mpn vin_V target_V load_A MHz uH DCR_mohm Ceff_uF ESR_mohm "
           "Vavg_V Imin_A Ipeak_A Irms_A ripple_mVpp DCR_loss_mW Ipeak_x1.2_A").split()


def simulate(folder, source, params):
    def update(m):
        key = m.group(1)
        return key+"="+format(params[key], ".13g") if key in params else m[0]

    deck = re.sub(r"\b(vi|vo|io|fs|lval|rdc|ceff|esr|rh|rl)=[\d.eE+-]+[a-zA-Z]*", update, source)
    path = folder/"case.cir"
    path.write_text(deck, encoding="ascii")
    subprocess.run([EXE, "-b", path.name], cwd=folder, timeout=45, check=True)
    log = path.with_suffix(".log").read_bytes()
    text = log.decode("utf-16" if b"\0" in log[:4] else "utf-8", errors="replace")
    m = {k: float(v) for k, v in re.findall(r"(?mi)^(\w+): [^\r\n=]*=([+.\deE-]+) FROM ", text)}
    if not {"peak", "valley", "rmsamps", "outavg", "ripple", "previous"} <= m.keys():
        raise RuntimeError(text[-540:])
    assert m["valley"] > 0 and abs(m["outavg"]-params["vo"]) < .002
    assert abs(m["previous"]-m["ripple"]) < .015*m["ripple"], m
    # Independent cross-check against the two steady-state PWM slopes.
    i, vi, vo = params["io"], params["vi"], params["vo"]
    high = vi-vo-i*(params["rh"]+params["rdc"])
    low = vo+i*(params["rl"]+params["rdc"])
    delta = high*low/((high+low)*params["fs"]*params["lval"])
    assert abs(m["peak"]-m["valley"]-delta) < .02*delta
    return m


def main():
    source = (ROOT/"buck_lc.cir").read_text(encoding="ascii")
    out = []
    for ref, vo, load in RAILS:
        # Stress points are sensitivities, not specified operating limits.
        for case, vi, i, mhz, uh, uf, esr, rh, rl in [
            ("budget", 12., load, 2.5, 2.2, 22., 3., .09, .04),
            ("low_LC", 13.2, load, 2., 1.76, 10., 6., .17, .07),
            ("3A_screen", 13.2, 3., 2., 1.232, 10., 6., .17, .07),
        ]:
            for mpn, rdc in PARTS:
                params = dict(vi=vi, vo=vo, io=i, fs=mhz*1e6, lval=uh*1e-6, rdc=rdc,
                              ceff=uf*1e-6, esr=esr*1e-3, rh=rh, rl=rl)
                with tempfile.TemporaryDirectory(prefix="fmc_lc_") as folder:
                    m = simulate(Path(folder), source, params)
                row = [ref, case, mpn, vi, vo, i, mhz, uh, rdc*1000, uf, esr, m["outavg"],
                       m["valley"], m["peak"], m["rmsamps"], m["ripple"]*1e3,
                       m["rmsamps"]**2*rdc*1e3, 1.2*m["peak"]]
                out.append([round(x, 6) if isinstance(x, float) else x for x in row])
                print(ref, case, mpn, f'{m["peak"]:.3f} A peak, {m["ripple"]*1e3:.3f} mVpp')
    with (ROOT/"buck_lc.csv").open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(COLUMNS)
        writer.writerows(out)


if __name__ == "__main__":
    main()
