"""cocotb testbench for ``rtl/sar_ctrl.v`` (toplevel: ``sar_ctrl_tb``).

Runs under Icarus Verilog through ``verification/run.py``. Each test closes
the loop around the controller with the ideal comparator, sample-and-hold and
CDAC modeled in ``sar_ctrl_tb.v`` and checks the digital sequence on its own:

* ``test_reset_leaves_controller_idle``
* ``test_bit_cycling_is_msb_first`` -- the ten trial words equal a Python
  reference model of the binary search
* ``test_sample_window_width_and_held_input`` -- ``sample_en`` lasts exactly
  ``SAMPLE_CYCLES`` cycles; the input present as it closes is converted and
  nothing after it reaches the comparator
* ``test_conversion_resolves_every_code_region`` -- the result equals the
  reference model across the code range
* ``test_valid_is_held_until_ready`` -- the end-of-conversion handshake
* ``test_start_is_ignored_while_busy`` -- a mid-conversion ``start`` changes
  nothing and the conversion length is fixed

Timing, in rising edges after the edge that accepts ``start`` (E0), with
S = ``SAMPLE_CYCLES``: the sample phase is [E0, ES); trial word ``k`` is on
``dac`` during [E(S+k), E(S+k+1)) for ``k = 0..9``; ``valid`` rises at E(S+10)
and the controller is idle again at E(S+11) when ``ready`` is high. A
conversion takes N+S+1 cycles, and back-to-back conversions (``start`` and
``ready`` held high) open a new sample every N+S+2 cycles.

S is read from the simulator plusarg that ``verification/run.py`` sets, so a
build with a different parameter value fails.

Written against cocotb 1.9 and 2.x: signal values are read through
:func:`value` (2.x returns ``LogicArray``, 1.x a ``BinaryValue``), time units
are passed positionally (``units=`` became ``unit=``) and the clock is
hand-driven (:func:`drive_clock`) because ``Clock.start()`` must be awaited
on 1.x and must not be on 2.x.
"""

import cocotb
from cocotb.triggers import ClockCycles, RisingEdge, Timer

N_BITS = 10
#: The sample-window width this run was asked to build (no default on purpose).
SAMPLE_CYCLES = int(cocotb.plusargs["SAR_SAMPLE_CYCLES"])
CODES = 1 << N_BITS
#: ``vin`` full scale: 65536 counts == VREF, so one LSB == 64 counts.
FS = 1 << 16
COUNTS_PER_LSB = FS // CODES
CLK_NS = 10
#: Sample window + one trial per bit + the ``valid`` cycle.
CONVERSION_CYCLES = SAMPLE_CYCLES + N_BITS + 1
#: Sustained sample-to-sample interval with ``start`` and ``ready`` held high:
#: the result is accepted on the edge that returns the controller to idle, and
#: ``start`` is only taken from idle, so the next sample opens one cycle later.
BACK_TO_BACK_CYCLES = CONVERSION_CYCLES + 1
#: Settle time after a rising edge before the DUT's registers are read.
SETTLE_NS = 1
#: Simulation time one test may take (the longest healthy test needs ~4 us).
TEST_TIMEOUT_NS = 20_000


def sar_test(func):
    """``@cocotb.test`` with a simulation timeout: a controller that never
    completes fails its test instead of hanging the simulator."""
    return cocotb.test(timeout_time=TEST_TIMEOUT_NS, timeout_unit="ns")(func)


def value(handle) -> int:
    """A signal's current value as an ``int`` (an X or Z raises)."""
    return int(handle.value)


def reference_sar(vin):
    """``(trial words, code)`` an ideal SAR controller produces for ``vin``.

    The same binary search the RTL performs, with the same comparator rule
    (``vin > dac * LSB`` keeps the bit), so a disagreement is an RTL fault,
    not a modelling difference.
    """
    code = 0
    trials = []
    for bit in range(N_BITS - 1, -1, -1):
        trial = code | (1 << bit)
        trials.append(trial)
        if vin > trial * COUNTS_PER_LSB:
            code = trial
    return trials, code


def floor_code(vin):
    """The code ``vin`` falls in by the quantizer's transfer characteristic."""
    return min(vin // COUNTS_PER_LSB, CODES - 1)


async def sync(dut):
    """Resume just after a rising edge, with that edge's register updates settled."""
    await RisingEdge(dut.clk)
    await Timer(SETTLE_NS, "ns")


async def idle(dut):
    """Resume just after the edge from which the controller is idle, ``start`` low.

    Bounded: a controller that stays busy fails here rather than hanging.
    """
    dut.start.value = 0
    for _ in range(2 * CONVERSION_CYCLES):
        await sync(dut)
        if not value(dut.busy):
            return
    raise AssertionError("the controller did not return to idle")


async def accept_start(dut, vin):
    """Offer ``vin`` and pulse ``start``; resume just after the accepting edge."""
    await idle(dut)
    dut.vin.value = vin
    dut.start.value = 1
    await sync(dut)
    dut.start.value = 0


async def close_window(dut):
    """From just after the accepting edge, check ``sample_en`` stays high for
    the rest of the window; resume just after the edge that drops it."""
    for cycle in range(SAMPLE_CYCLES):
        assert value(dut.sample_en) == 1, (
            f"sample_en must be high for {SAMPLE_CYCLES} cycles, low in cycle {cycle}"
        )
        assert value(dut.busy) == 1
        assert value(dut.valid) == 0
        await sync(dut)
    assert value(dut.sample_en) == 0, f"sample_en must last {SAMPLE_CYCLES} cycles, no longer"


async def convert(dut, vin):
    """Run one conversion with ``ready`` high; return ``(trial words, code)``.

    Asserts the sample phase, the ``valid`` pulse and the return to idle
    around the conversion.
    """
    await accept_start(dut, vin)
    assert value(dut.sample_en) == 1, "sample_en must follow an accepted start"
    assert value(dut.dac) == value(dut.data), "no trial may open during the window"
    await close_window(dut)                    # sample phase closes: MSB trial
    trials = [value(dut.dac)]
    for _ in range(N_BITS - 1):
        await sync(dut)                        # next trial word
        assert value(dut.sample_en) == 0
        assert value(dut.valid) == 0
        assert value(dut.busy) == 1
        trials.append(value(dut.dac))
    await sync(dut)                            # last decision in: result valid
    assert value(dut.valid) == 1, "valid must rise after the last trial"
    assert value(dut.busy) == 1
    code = value(dut.data)
    assert value(dut.dac) == code, "dac must settle on the result"
    await sync(dut)                            # accepted (ready high): idle
    assert value(dut.valid) == 0, "valid must drop once the result is accepted"
    assert value(dut.busy) == 0
    return trials, code


async def drive_clock(dut):
    """A ``CLK_NS`` clock, first rising edge at half a period.

    Hand-driven rather than ``cocotb.clock.Clock``: ``Clock.start()`` must be
    awaited on cocotb 1.x and must not be on 2.x, while ``start_soon`` is the
    same on both.
    """
    while True:
        dut.clk.value = 0
        await Timer(CLK_NS // 2, "ns")
        dut.clk.value = 1
        await Timer(CLK_NS // 2, "ns")


def start_clock(dut):
    cocotb.start_soon(drive_clock(dut))


async def bring_up(dut):
    """Start the clock, hold reset for two cycles, resume just after release."""
    start_clock(dut)
    dut.rst_n.value = 0
    dut.start.value = 0
    dut.ready.value = 1
    dut.vin.value = 0
    await ClockCycles(dut.clk, 2)
    await Timer(SETTLE_NS, "ns")
    dut.rst_n.value = 1
    await sync(dut)
    await sync(dut)


@sar_test
async def test_reset_leaves_controller_idle(dut):
    start_clock(dut)
    dut.rst_n.value = 0
    dut.start.value = 0
    dut.ready.value = 1
    dut.vin.value = 0
    await ClockCycles(dut.clk, 3)
    await Timer(SETTLE_NS, "ns")
    assert value(dut.busy) == 0
    assert value(dut.valid) == 0
    assert value(dut.sample_en) == 0
    assert value(dut.dac) == 0
    assert value(dut.data) == 0
    dut.rst_n.value = 1
    await ClockCycles(dut.clk, 5)
    await Timer(SETTLE_NS, "ns")
    assert value(dut.busy) == 0
    assert value(dut.valid) == 0
    assert value(dut.sample_en) == 0
    assert value(dut.dac) == 0, "an idle controller must not open a trial on its own"


@sar_test
async def test_bit_cycling_is_msb_first(dut):
    await bring_up(dut)
    for vin in (0, 20 * COUNTS_PER_LSB + 7, 512 * COUNTS_PER_LSB, 682 * COUNTS_PER_LSB + 33,
                FS - 1):
        trials, code = await convert(dut, vin)
        expected_trials, expected_code = reference_sar(vin)
        assert len(trials) == N_BITS
        assert trials == expected_trials, (
            f"trial words for vin={vin}: {trials} != {expected_trials}"
        )
        assert code == expected_code
        # Each trial word: decided bits above, the trial bit set, zeros below.
        for index, trial in enumerate(trials):
            bit = N_BITS - 1 - index
            assert trial & ((1 << bit) - 1) == 0, "bits below the trial bit must be 0"
            assert trial >> bit & 1 == 1, "the trial bit must be set"


@sar_test
async def test_sample_window_width_and_held_input(dut):
    await bring_up(dut)
    held = 300 * COUNTS_PER_LSB + 11
    stray = 900 * COUNTS_PER_LSB

    # The input present as the sample phase closes is the one converted, even
    # when it moved in the window's last cycle: the S&H tracks until then.
    await accept_start(dut, held)
    for _ in range(SAMPLE_CYCLES - 1):
        assert value(dut.sample_en) == 1
        await sync(dut)
    assert value(dut.sample_en) == 1, f"sample_en must be high for {SAMPLE_CYCLES} cycles"
    assert value(dut.dac) == 0, "no trial may open during the window"
    await Timer(CLK_NS // 2, "ns")
    dut.vin.value = stray
    await sync(dut)                            # sample phase closes
    assert value(dut.sample_en) == 0
    assert value(dut.dac) == 1 << (N_BITS - 1), "the MSB trial must open as sample_en drops"
    await ClockCycles(dut.clk, N_BITS)
    await Timer(SETTLE_NS, "ns")
    assert value(dut.valid) == 1
    assert value(dut.data) == reference_sar(stray)[1], \
        "the sample is whatever the input was as the sample phase closed"

    # Moving the input after the sample instant must not reach the comparator.
    await accept_start(dut, held)
    await close_window(dut)                    # sample phase closes: input is held
    dut.vin.value = stray
    await ClockCycles(dut.clk, N_BITS)
    await Timer(SETTLE_NS, "ns")
    assert value(dut.valid) == 1
    assert value(dut.data) == reference_sar(held)[1], "the result must track the held input"
    await ClockCycles(dut.clk, 1)
    await Timer(SETTLE_NS, "ns")
    assert value(dut.busy) == 0

    # `start` arriving just after and just before a clock edge: one conversion
    # either way, with one unbroken sample window of the right width.
    for lead_ns in (1, CLK_NS - 2):
        await idle(dut)
        dut.vin.value = held
        dut.start.value = 1
        await Timer(lead_ns, "ns")
        await sync(dut)                        # start accepted
        dut.start.value = 0
        window = [value(dut.sample_en)]
        for _ in range(CONVERSION_CYCLES + 1):
            await sync(dut)
            window.append(value(dut.sample_en))
            if not value(dut.busy):
                break
        assert not value(dut.busy), "the conversion did not finish in time"
        assert window == [1] * SAMPLE_CYCLES + [0] * (len(window) - SAMPLE_CYCLES), (
            f"sample_en must be high for exactly {SAMPLE_CYCLES} consecutive cycles: {window}"
        )
        assert value(dut.data) == reference_sar(held)[1]


@sar_test
async def test_conversion_resolves_every_code_region(dut):
    await bring_up(dut)
    for code in (0, 1, 2, 127, 128, 255, 256, 340, 511, 512, 513, 682, 1000, 1021, 1022, 1023):
        vin = min(code * COUNTS_PER_LSB + COUNTS_PER_LSB // 3, FS - 1)
        trials, result = await convert(dut, vin)
        expected_trials, expected_code = reference_sar(vin)
        assert trials == expected_trials
        assert result == expected_code
        assert abs(result - floor_code(vin)) <= 1, (
            f"vin={vin}: code {result} is more than one code from {floor_code(vin)}"
        )
        assert result == code, f"vin={vin} should convert to code {code}, got {result}"


@sar_test
async def test_valid_is_held_until_ready(dut):
    await bring_up(dut)
    vin = 470 * COUNTS_PER_LSB + 5
    expected = reference_sar(vin)[1]
    await accept_start(dut, vin)
    await ClockCycles(dut.clk, SAMPLE_CYCLES + N_BITS)
    await Timer(SETTLE_NS, "ns")
    assert value(dut.valid) == 1
    assert value(dut.data) == expected

    dut.ready.value = 0
    for _ in range(4):
        await sync(dut)
        assert value(dut.valid) == 1, "valid must stay high while ready is low"
        assert value(dut.data) == expected, "data must hold while ready is low"
        assert value(dut.busy) == 1, "the controller is not idle until the result is taken"

    # A start offered while the result is pending is not a conversion.
    dut.vin.value = 100 * COUNTS_PER_LSB
    dut.start.value = 1
    await sync(dut)
    dut.start.value = 0
    dut.vin.value = vin
    assert value(dut.sample_en) == 0, "start must be ignored while a result is pending"
    assert value(dut.valid) == 1
    assert value(dut.data) == expected

    dut.ready.value = 1
    await sync(dut)                            # result accepted
    assert value(dut.valid) == 0
    assert value(dut.busy) == 0
    assert value(dut.data) == expected, "data is kept after the handshake"
    assert (await convert(dut, vin))[1] == expected


@sar_test
async def test_start_is_ignored_while_busy(dut):
    await bring_up(dut)
    vin = 154 * COUNTS_PER_LSB + 9
    expected_trials, expected_code = reference_sar(vin)
    await accept_start(dut, vin)
    edges = 0
    trials = []
    # Re-assert start inside the sample window and amid the bit cycles.
    pulses = (0, SAMPLE_CYCLES + N_BITS // 2)
    while value(dut.busy) and edges <= 2 * CONVERSION_CYCLES:
        dut.start.value = int(edges in pulses)
        await sync(dut)
        edges += 1
        assert value(dut.sample_en) == int(edges < SAMPLE_CYCLES), (
            f"a start while busy must not move the sample window (edge {edges})"
        )
        if edges >= SAMPLE_CYCLES and value(dut.busy) and not value(dut.valid):
            trials.append(value(dut.dac))
    assert not value(dut.busy), "the conversion did not finish in time"
    assert value(dut.sample_en) == 0
    assert edges == CONVERSION_CYCLES, (
        f"a conversion must take {CONVERSION_CYCLES} cycles after start, saw {edges}"
    )
    assert trials == expected_trials, trials
    assert value(dut.data) == expected_code


@sar_test
async def test_back_to_back_sample_interval(dut):
    """With ``start`` and ``ready`` held high the controller converts
    continuously; the sample-to-sample interval is N + SAMPLE_CYCLES + 2
    cycles, one more than a conversion, because ``start`` is only taken from
    idle, one edge after the result is accepted."""
    await bring_up(dut)
    vins = [(k * 311 + 17) % CODES * COUNTS_PER_LSB + 7 for k in (3, 5, 8)]
    decoy = CODES // 2 * COUNTS_PER_LSB + 7
    dut.vin.value = decoy
    dut.ready.value = 1
    dut.start.value = 1
    sample_edges, windows, valid_edges, codes = [], [], [], []
    previous = 0
    for edge in range(4 * BACK_TO_BACK_CYCLES):
        await sync(dut)
        sample_en = value(dut.sample_en)
        if sample_en:
            if not previous:
                sample_edges.append(edge)
                windows.append(0)
            windows[-1] += 1
            # Only the input present as the window closes may be converted.
            last = windows[-1] == SAMPLE_CYCLES
            dut.vin.value = vins[min(len(windows), len(vins)) - 1] if last else decoy
        previous = sample_en
        rises = value(dut.sample_rises)
        falls = value(dut.sample_falls)
        assert (rises, falls) == (len(windows), len(windows) - sample_en), (
            f"unexpected sample_en transitions at clock {edge}: {rises} rises, {falls} falls"
        )
        if value(dut.valid):
            valid_edges.append(edge)
            codes.append(value(dut.data))
        if len(codes) == len(vins):
            break
    dut.start.value = 0
    assert len(codes) == len(vins), f"expected {len(vins)} results, saw {len(codes)}"
    assert windows == [SAMPLE_CYCLES] * len(vins), (
        f"each window must last {SAMPLE_CYCLES} cycles, saw {windows}"
    )
    steps = [b - a for a, b in zip(sample_edges, sample_edges[1:])]
    assert steps == [BACK_TO_BACK_CYCLES] * (len(vins) - 1), (
        f"sample_en must recur every {BACK_TO_BACK_CYCLES} cycles, saw {steps}"
    )
    steps = [b - a for a, b in zip(valid_edges, valid_edges[1:])]
    assert steps == [BACK_TO_BACK_CYCLES] * (len(vins) - 1), (
        f"valid must recur every {BACK_TO_BACK_CYCLES} cycles, saw {steps}"
    )
    assert valid_edges[0] - sample_edges[0] == CONVERSION_CYCLES - 1
    assert codes == [reference_sar(v)[1] for v in vins], codes
