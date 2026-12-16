"""Coherent-sampling FFT grader: SNDR, ENOB, SFDR and THD of an ADC code stream.

BLOCK-SPECIFIC (sg13g2-sar-adc), modeled on ``2AMLogic/sky130-sar-adc``'s
``sim/full-conversion-transient/dynamic_enob.py`` (issue #603 there) and the
``sim/adc-enob-fft`` bench of ``2AMLogic/gf180-sar-adc``. Standard library
only, like the rest of ``sim/harness``: no numpy is available to the harness
and none is assumed here.

METHOD (IEEE 1241-style dynamic test):

* Coherent sampling, no window. The input tone sits exactly on FFT bin
  ``tone_bin`` of an ``N``-point record (``f_in = tone_bin * f_s / N``) with
  ``N`` a power of two and ``tone_bin`` coprime to ``N``, so the record holds
  an integer number of input cycles, every sample lands on a distinct input
  phase, and the tone's energy falls entirely in one bin. No leakage, so no
  window is needed -- a window would smear the tone into its neighbours and
  the noise sum would have to exclude them.
* Single-sided power spectrum over bins ``0..N/2``. Bin 0 (DC) is excluded
  from both signal and noise. The signal is bin ``tone_bin``.
* ``SNDR = 10*log10(P_signal / P_noise+distortion)``, where noise +
  distortion is every other bin; ``ENOB = (SNDR - 1.76 dB) / 6.02 dB``.
* ``SFDR = 10*log10(P_signal / P_largest spur)``, the spur being the largest
  non-DC, non-tone bin (harmonic or not).
* ``THD = 10*log10(P_harmonics / P_signal)`` over the first ``n_harmonics``
  harmonics, each folded into the one-sided spectrum (``k * tone_bin mod N``,
  mirrored about ``N/2``) so an aliased harmonic is still counted, once per
  distinct bin; 0 dB means the harmonics carry as much power as the signal,
  more negative is better. When every harmonic folds onto DC or the tone it is
  ``None``, never a made-up number.
* ENOB is also reported normalised to a full-scale sine
  (``sndr_fs_db`` / ``enob_fs_bit``). That assumes the noise floor does not
  depend on amplitude -- true of quantization and thermal noise, false of
  amplitude-dependent distortion -- so it is labelled an extrapolation
  wherever it is used.

LIMITS come from config, never from code: :func:`grade` checks the metrics
in :data:`METRICS` against a ``limits`` mapping (:mod:`grade`).

Fixtures: :func:`sine_samples`, :func:`ideal_quantize` and
:func:`ideal_quantized_sine` generate the code stream an ideal ``n_bits``
quantizer produces for the same record, so a measured result is compared
with the ideal quantizer at identical ``N``, bin, amplitude and phase. On a
short record the ideal quantizer's own SNDR estimate is itself noisy, which
is why that comparison -- not the textbook ``6.02*N + 1.76`` -- is the
meaningful one for a single capture.
"""

from __future__ import annotations

import cmath
import math

from .grade import grade as _grade

ENOB_DB_PER_BIT = 6.02
ENOB_DB_OFFSET = 1.76

#: Metrics :func:`grade` holds to limits, as returned by :func:`analyze`.
METRICS = ("sndr_db", "enob_bit", "sfdr_db", "thd_db")

#: A noise-free stream has infinite SNDR; the noise is floored at this
#: fraction of the signal power so the figure stays finite and obviously ideal.
_NOISE_FLOOR_FRACTION = 1e-30


def is_power_of_two(n: int) -> bool:
    return isinstance(n, int) and not isinstance(n, bool) and n > 0 and (n & (n - 1)) == 0


def check_coherent(n: int, tone_bin: int) -> None:
    """Raise ValueError unless ``(n, tone_bin)`` is a valid coherent plan:
    ``n`` a power of two >= 8, ``0 < tone_bin < n/2``, ``gcd(tone_bin, n) == 1``."""
    if not is_power_of_two(n) or n < 8:
        raise ValueError(f"record length N={n} must be a power of two >= 8")
    if isinstance(tone_bin, bool) or not isinstance(tone_bin, int):
        raise ValueError(f"tone bin {tone_bin!r} must be an integer")
    if not 0 < tone_bin < n // 2:
        raise ValueError(f"tone bin {tone_bin} must lie strictly between 0 and N/2={n // 2}")
    if math.gcd(tone_bin, n) != 1:
        raise ValueError(
            f"tone bin {tone_bin} is not coprime to N={n}: the record would revisit "
            "the same input phases and not exercise N distinct codes"
        )


def fft(x: list) -> list[complex]:
    """Iterative radix-2 decimation-in-time FFT, ``X[k] = sum x[n] e^{-j2pi kn/N}``
    (no normalisation). ``len(x)`` must be a power of two."""
    n = len(x)
    if not is_power_of_two(n):
        raise ValueError(f"FFT length {n} is not a power of two")
    a = [complex(v) for v in x]
    j = 0
    for i in range(1, n):
        bit = n >> 1
        while j & bit:
            j ^= bit
            bit >>= 1
        j |= bit
        if i < j:
            a[i], a[j] = a[j], a[i]
    size = 2
    while size <= n:
        half = size // 2
        w_step = cmath.exp(-2j * math.pi / size)
        for start in range(0, n, size):
            w = 1 + 0j
            for k in range(half):
                u = a[start + k]
                v = a[start + k + half] * w
                a[start + k] = u + v
                a[start + k + half] = u - v
                w *= w_step
        size *= 2
    return a


def power_spectrum(samples: list[float]) -> list[float]:
    """Single-sided power spectrum, bins ``0..N/2``, scaled so a sine of peak
    amplitude ``A`` on an interior bin reads ``A**2 / 2`` (its mean-square
    value) and the bins sum to the record's mean-square value (Parseval)."""
    n = len(samples)
    spec = fft(samples)
    out = []
    for k in range(n // 2 + 1):
        p = abs(spec[k]) ** 2 / n**2
        if 0 < k < n // 2:
            p *= 2.0
        out.append(p)
    return out


def enob_from_sndr(sndr_db: float) -> float:
    """``(SNDR - 1.76 dB) / 6.02 dB``."""
    return (sndr_db - ENOB_DB_OFFSET) / ENOB_DB_PER_BIT


def sndr_from_enob(enob_bit: float) -> float:
    """Inverse of :func:`enob_from_sndr`."""
    return ENOB_DB_PER_BIT * enob_bit + ENOB_DB_OFFSET


def ideal_snr_db(n_bits: int) -> float:
    """Textbook quantization SNR of an ideal ``n_bits`` ADC: ``6.02*N + 1.76`` dB."""
    return sndr_from_enob(n_bits)


def sine_samples(
    n: int, tone_bin: int, amplitude: float, phase_rad: float = 0.0, offset: float = 0.0
) -> list[float]:
    """``offset + amplitude * sin(2*pi*tone_bin*i/N + phase_rad)``, ``i = 0..N-1``:
    the continuous-valued input a coherent record samples."""
    return [
        offset + amplitude * math.sin(2.0 * math.pi * tone_bin * i / n + phase_rad)
        for i in range(n)
    ]


def ideal_quantize(value_codes: float, n_bits: int) -> int:
    """Ideal mid-tread offset-binary quantizer on a code-unit input scale
    (mid-scale = ``2**(n_bits-1)``): round half up, clamp to the code range."""
    return max(0, min(2**n_bits - 1, int(math.floor(value_codes + 0.5))))


def ideal_quantized_sine(
    n: int, tone_bin: int, amplitude_fraction: float, n_bits: int, phase_rad: float = 0.0
) -> list[int]:
    """Code stream of an ideal ``n_bits`` quantizer sampling a sine of peak
    amplitude ``amplitude_fraction`` of full scale (full scale =
    ``2**(n_bits-1)`` codes peak, centred on mid-scale) on the coherent plan
    ``(n, tone_bin)`` with initial phase ``phase_rad``."""
    half = 2 ** (n_bits - 1)
    return [
        ideal_quantize(v, n_bits)
        for v in sine_samples(n, tone_bin, amplitude_fraction * half, phase_rad, float(half))
    ]


def harmonic_bins(tone_bin: int, n: int, n_harmonics: int = 9) -> list[int]:
    """One-sided FFT bins holding harmonics ``2 .. n_harmonics+1`` of the tone.

    A harmonic above Nyquist is not lost in a sampled record: it folds back
    into ``0 .. N/2`` (``h*tone mod N``, mirrored about ``N/2``). Each order is
    folded, and a bin is listed once, in order of first appearance. A harmonic
    that folds onto DC or onto the tone itself cannot be told apart from them
    and is left out.
    """
    bins: list[int] = []
    for order in range(2, n_harmonics + 2):
        folded = (order * tone_bin) % n
        folded = min(folded, n - folded)
        if folded in (0, tone_bin) or folded in bins:
            continue
        bins.append(folded)
    return bins


def _check_code_stream(codes, n_bits: int) -> list[float]:
    if isinstance(n_bits, bool) or not isinstance(n_bits, int) or n_bits < 1:
        raise ValueError(f"n_bits must be an integer >= 1, got {n_bits!r}")
    top = 2**n_bits - 1
    values: list[float] = []
    for i, code in enumerate(codes):
        if isinstance(code, bool) or not isinstance(code, (int, float)) or not math.isfinite(code):
            raise ValueError(f"code stream sample {i} is missing or non-finite ({code!r})")
        if not 0 <= code <= top:
            raise ValueError(
                f"code stream sample {i} is {code!r}, outside the {n_bits}-bit code range 0..{top}"
            )
        values.append(float(code))
    return values


def analyze(codes, tone_bin: int, n_bits: int, n_harmonics: int = 9) -> dict:
    """SNDR / ENOB / SFDR / THD of a coherently-sampled ADC output-code stream.

    ``codes`` holds one output code (``0 .. 2**n_bits - 1``) per conversion,
    ``len(codes)`` being the record length ``N``. Raises ValueError for an
    invalid coherent plan (:func:`check_coherent`) or a stream holding a
    missing, non-finite or out-of-range code -- one bad conversion invalidates
    a coherent record, so nothing is ever silently dropped or zero-filled.

    Returns a dict of the metrics in :data:`METRICS` plus what they were
    derived from: ``n``, ``tone_bin``, ``n_bits``, ``n_harmonics``,
    ``harmonic_bins``, ``signal_power``, ``noise_power`` (noise + distortion),
    ``harmonic_power``, ``peak_bin`` (largest non-DC bin; equals ``tone_bin``
    for a sane capture), ``spur_bin``, ``amplitude_codes``,
    ``full_scale_amplitude_codes``, ``amplitude_dbfs``, ``sndr_fs_db`` /
    ``enob_fs_bit`` (full-scale normalised -- an extrapolation, see the module
    docstring), ``dc_codes``, ``n_at_rails`` (codes pinned at 0 or full
    scale, i.e. clipping) and ``spectrum`` (the single-sided power spectrum
    itself).
    """
    if isinstance(codes, (str, bytes)) or not hasattr(codes, "__len__"):
        raise ValueError("codes must be a sequence of ADC output codes")
    n = len(codes)
    check_coherent(n, tone_bin)
    if isinstance(n_harmonics, bool) or not isinstance(n_harmonics, int) or n_harmonics < 0:
        raise ValueError(f"n_harmonics must be an integer >= 0, got {n_harmonics!r}")
    vals = _check_code_stream(codes, n_bits)

    spec = power_spectrum(vals)
    signal = spec[tone_bin]
    if signal <= 0.0:
        raise ValueError("no signal power in the tone bin")
    noise = sum(p for k, p in enumerate(spec) if k not in (0, tone_bin))
    harmonics = harmonic_bins(tone_bin, n, n_harmonics)
    harmonic_power = sum(spec[k] for k in harmonics)
    floor = signal * _NOISE_FLOOR_FRACTION
    sndr_db = 10.0 * math.log10(signal / max(noise, floor))
    non_dc = range(1, n // 2 + 1)
    peak_bin = max(non_dc, key=lambda k: spec[k])
    spurs = [k for k in non_dc if k != tone_bin]
    spur_bin = max(spurs, key=lambda k: spec[k])
    amplitude = math.sqrt(2.0 * signal)
    fs_amp = float(2 ** (n_bits - 1))
    amplitude_dbfs = 20.0 * math.log10(amplitude / fs_amp)
    sndr_fs_db = sndr_db - amplitude_dbfs

    return dict(
        n=n,
        tone_bin=tone_bin,
        n_bits=n_bits,
        n_harmonics=n_harmonics,
        harmonic_bins=harmonics,
        signal_power=signal,
        noise_power=noise,
        harmonic_power=harmonic_power,
        sndr_db=sndr_db,
        enob_bit=enob_from_sndr(sndr_db),
        sfdr_db=10.0 * math.log10(signal / max(spec[spur_bin], floor)),
        spur_bin=spur_bin,
        thd_db=(
            10.0 * math.log10(max(harmonic_power, floor) / signal) if harmonics else None
        ),
        peak_bin=peak_bin,
        amplitude_codes=amplitude,
        full_scale_amplitude_codes=fs_amp,
        amplitude_dbfs=amplitude_dbfs,
        sndr_fs_db=sndr_fs_db,
        enob_fs_bit=enob_from_sndr(sndr_fs_db),
        dc_codes=math.sqrt(spec[0]),
        n_at_rails=sum(1 for v in vals if v <= 0 or v >= 2**n_bits - 1),
        spectrum=spec,
    )


def grade(result: dict, limits: dict) -> list[dict]:
    """Check an :func:`analyze` result's :data:`METRICS` against ``limits``
    (``{"enob_bit": {"min": ..}, ...}``); returns the failures, empty == pass."""
    return _grade({name: result[name] for name in METRICS}, limits, known=METRICS)
