"""Compare outputs at the same frequency. CH2 already has differential polarity compensation."""
import re
import subprocess
from argparse import ArgumentParser
from pathlib import Path
import numpy as np
from spice import design, sim
from sweep import run
from records import read
from metrics import write

destination = sim.parent/'docs'


def deck(ch, returns, model='after', mhz=200, reference=None):
    text = None
    if reference:
        if not re.fullmatch('[0-9a-f]{7,40}', reference):
            raise ValueError("Expected a local commit hash")
        text = subprocess.check_output(['git', 'show', f'{reference}:sim/CH{ch}_routed.cir'],
                                       cwd=sim.parent, encoding='utf8')
    return design(ch, model, returns, mhz, source=text)


def response(text):
    r = run(text)
    f, v = r['frequency'].real, r['v(load)']
    assert np.all(np.diff(f) > 0) and f[0] == 1 and f[-1] >= 220e6
    return f, v


def difference(f, a, b):
    assert abs(np.angle(b[0]/a[0])) < .01, 'Check DAC polarity'
    phase = np.unwrap(np.angle(b/a))
    group = -np.gradient(phase, 2*np.pi*f, edge_order=2)*1e12
    return group, np.degrees(phase), 20*np.log10(abs(b/a))


def compare(ref=None):
    returns = read()
    checks, sweep = [], []
    cases = [('matched', 'after', 200, None),
             ('matched_ideal_return', 'ideal', 200, None),
             ('matched_1GHz_return', 'after', 1000, None)]
    if ref:
        cases.insert(0, (ref, 'after', 200, ref))
    for case, model, mhz, baseline in cases:
        a, b = [deck(ch, returns, model, mhz, baseline) for ch in (1, 2)]
        f, v1 = response(a)
        end = np.argmin(abs(f-200e6))
        assert abs(f[end]-200e6) < 1
        pb = slice(0, end+1)

        def evaluate(name, text, sample=False):
            fb, v2 = response(text)
            np.testing.assert_array_equal(f, fb)
            group, phase, gain = difference(f, v1, v2)
            checks.append([name, group[0], group[end], max(abs(group[pb])),
                           phase[end], max(abs(phase[pb])), max(abs(gain[pb]))])
            print(name, 'max abs skew (ps)', round(checks[-1][3], 6), flush=True)
            if sample:
                for i in range(0, end+1, 10):
                    sweep.append([name, f[i]/1e6, group[i], phase[i], gain[i]])

        evaluate(case, b, baseline or case == 'matched')
        if case == 'matched':
            # Perturb just one component in CH2 to illustrate sensitivity, not a tolerance yield.
            for refdes, nominal, perturbed in [('C125', '8.2p', '8.282p'), ('L9', '27n', '27.27n')]:
                edited, count = re.subn(r'^('+refdes+r' \S+ \S+ )'+re.escape(nominal)+r'\b',
                                        lambda m: m[1]+perturbed, b, flags=re.M)
                assert count == 1
                evaluate(f'{refdes}_plus_1pct', edited)
    write(destination, 'channel_delay', 'case skew_1Hz_ps skew_200MHz_ps max_abs_skew_ps '
          'phase_200MHz_deg max_abs_phase_deg max_abs_gain_dB', checks)
    write(destination, 'channel_delay_sweep', 'case MHz CH2_minus_CH1_ps phase_deg gain_dB', sweep)


if __name__ == '__main__':
    parser = ArgumentParser()
    parser.add_argument('--baseline', help='Optional earlier local commit with routed decks')
    compare(parser.parse_args().baseline)
