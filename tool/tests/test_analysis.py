"""Measurements on audio, against synthetic ground truth.

Each test builds a signal whose answer is known by construction — shifted by N
samples, scaled by exactly 1 dB, filtered by a biquad whose response has a
closed form — and checks the measurement recovers it. None of them uses a
recording of the thing being tested. Skipped when the optional `audio` extra
(numpy) is not installed.
"""

from __future__ import annotations

import math

import pytest

np = pytest.importorskip("numpy")

from sushi_rig import analysis, signals  # noqa: E402

SR = 48000


def delayed(x, samples):
    """x shifted later by `samples`, same length, zero-filled at the start."""
    out = np.zeros_like(x)
    out[samples:] = x[:len(x) - samples]
    return out


def gain_db(x, db):
    return x * 10 ** (db / 20)


def peaking_eq_coefficients(sr, f0, gain_db_, q):
    """RBJ Audio EQ Cookbook peaking filter, as (b, a)."""
    a_ = 10 ** (gain_db_ / 40)
    w0 = 2 * math.pi * f0 / sr
    alpha = math.sin(w0) / (2 * q)
    b = [1 + alpha * a_, -2 * math.cos(w0), 1 - alpha * a_]
    a = [1 + alpha / a_, -2 * math.cos(w0), 1 - alpha / a_]
    return [c / a[0] for c in b], [c / a[0] for c in a]


def biquad_magnitude_db(b, a, f, sr):
    """The exact response of the biquad at f, straight from its coefficients."""
    z = np.exp(-1j * 2 * math.pi * f / sr)
    h = (b[0] + b[1] * z + b[2] * z ** 2) / (a[0] + a[1] * z + a[2] * z ** 2)
    return 20 * math.log10(abs(h))


def apply_biquad(x, b, a):
    """Run a biquad over x. The impulse response is found by recursion and then
    applied by FFT convolution; a pure-Python sample loop over seconds of audio
    would make these tests slow."""
    ir = np.zeros(8192)
    x1 = x2 = y1 = y2 = 0.0
    for n in range(len(ir)):
        xn = 1.0 if n == 0 else 0.0
        yn = b[0] * xn + b[1] * x1 + b[2] * x2 - a[1] * y1 - a[2] * y2
        x2, x1, y2, y1 = x1, xn, y1, yn
        ir[n] = yn
    size = 1 << (len(x) + len(ir)).bit_length()
    return np.fft.irfft(np.fft.rfft(x, size) * np.fft.rfft(ir, size), size)[:len(x)]


# --------------------------------------------------------------------------- #
# Levels
# --------------------------------------------------------------------------- #

def test_peak_and_rms_of_a_known_sine():
    x = signals.sine(SR, 1.0, 1000, level_dbfs=-6.0)
    assert analysis.peak_dbfs(x) == pytest.approx(-6.0, abs=1e-6)
    # RMS of a sine is peak / sqrt(2): 3.01 dB below.
    assert analysis.rms_dbfs(x) == pytest.approx(-6.0 - 3.0103, abs=1e-3)


def test_full_scale_square_is_zero_dbfs_both_ways():
    x = np.tile([[1.0], [-1.0]], (100, 1))
    assert analysis.peak_dbfs(x) == 0.0
    assert analysis.rms_dbfs(x) == pytest.approx(0.0)


def test_silence_is_minus_infinity_not_a_floor():
    z = signals.silence(SR, 0.1)
    assert analysis.peak_dbfs(z) == -math.inf
    assert analysis.rms_dbfs(z) == -math.inf


def test_one_dimensional_input_is_mono_and_empty_input_is_refused():
    assert analysis.peak_dbfs(np.array([0.5, -0.25])) == pytest.approx(-6.0206, abs=1e-3)
    with pytest.raises(ValueError):
        analysis.peak_dbfs(np.array([]))


# --------------------------------------------------------------------------- #
# Safety checks
# --------------------------------------------------------------------------- #

def test_a_healthy_signal_has_no_findings():
    assert analysis.safety_findings(signals.pink_noise(SR, 1.0, -12.0), SR) == []


def test_nan_is_found_with_its_position():
    x = signals.sine(SR, 0.1, 440)
    x[123, 0] = np.nan
    finding = analysis.check_finite(x)
    assert finding.check == "non_finite"
    assert "1 NaN" in finding.message and "frame 123" in finding.message


def test_inf_is_found_and_counted_separately_from_nan():
    x = signals.sine(SR, 0.1, 440, channels=2)
    x[5, 1] = np.inf
    x[9, 0] = -np.inf
    x[7, 0] = np.nan
    finding = analysis.check_finite(x)
    assert "1 NaN and 2 Inf" in finding.message


def test_the_first_non_finite_sample_is_the_earliest_frame_then_the_lowest_channel():
    """One lookup, shared by check_finite and test_render_spread.py."""
    x = signals.sine(SR, 0.1, 440, channels=2)
    assert analysis.first_non_finite(analysis.non_finite_mask(x)) is None
    x[40, 0] = np.nan
    x[9, 1] = np.inf
    x[9, 0] = 1.0
    bad = analysis.non_finite_mask(x)
    assert analysis.first_non_finite(bad) == (9, 1)
    assert "the first is at frame 9, channel 1" in analysis.check_finite(x).message
    mono = signals.sine(SR, 0.1, 440)
    mono[17] = np.nan
    assert analysis.first_non_finite(analysis.non_finite_mask(mono)) == (17, 0)


def test_non_finite_is_reported_alone_because_the_other_numbers_would_be_garbage():
    x = signals.sine(SR, 0.1, 440)
    x[10, 0] = np.nan
    findings = analysis.safety_findings(x, SR)
    assert [f.check for f in findings] == ["non_finite"]


def test_dc_offset_is_found_when_added_to_a_clean_signal():
    clean = signals.sine(SR, 1.0, 1000, level_dbfs=-12.0)
    assert analysis.check_dc_offset(clean, threshold_dbfs=-60.0) is None
    finding = analysis.check_dc_offset(clean + 0.05, threshold_dbfs=-60.0)  # 0.05 = -26 dBFS
    assert finding.check == "dc_offset"
    assert "-26.0 dBFS" in finding.message


def test_dc_offset_on_one_channel_only_names_that_channel():
    x = signals.sine(SR, 1.0, 1000, level_dbfs=-12.0, channels=2)
    x[:, 1] += 0.1
    assert "channel 1" in analysis.check_dc_offset(x, -60.0).message


def test_peak_over_ceiling_is_strict_and_reports_the_measurement():
    x = signals.sine(SR, 0.1, 440, level_dbfs=-1.0)
    assert analysis.check_peak_ceiling(x, ceiling_dbfs=-1.0 + 1e-6) is None
    finding = analysis.check_peak_ceiling(x, ceiling_dbfs=-3.0)
    assert finding.check == "peak_over_ceiling"
    assert "-1.00 dBFS" in finding.message and "-3.00 dBFS" in finding.message


def test_overs_above_zero_dbfs_are_caught_at_the_default_ceiling():
    assert analysis.safety_findings(gain_db(signals.sine(SR, 0.5, 440, 0.0), 3.0), SR)[0].check == "peak_over_ceiling"


def test_whole_signal_silence_is_found_but_a_quiet_signal_is_not():
    assert analysis.check_silence(signals.silence(SR, 0.5), SR, -80.0).check == "silence"
    assert analysis.check_silence(signals.sine(SR, 0.5, 440, -60.0), SR, -80.0) is None


def test_whole_length_silence_ignores_a_dropout_but_a_window_catches_it():
    x = signals.sine(SR, 2.0, 440, -12.0)
    x[SR // 2:SR // 2 + 4800] = 0.0  # 100 ms dropout starting at 0.5 s
    assert analysis.check_silence(x, SR, -80.0) is None
    finding = analysis.check_silence(x, SR, -80.0, window_s=0.05)
    assert finding.check == "silence"
    assert "0.500 s" in finding.message


def test_silence_window_finds_a_dropout_at_any_alignment_and_not_a_shorter_one():
    x = signals.sine(SR, 2.0, 440, -12.0)
    x[1000:1000 + 2400] = 0.0                                   # 50 ms, awkwardly aligned
    assert analysis.check_silence(x, SR, -80.0, window_s=0.05) is not None
    assert analysis.check_silence(x, SR, -80.0, window_s=0.06) is None


def test_silence_on_one_channel_of_a_stereo_pair_is_found():
    x = signals.sine(SR, 0.5, 440, channels=2)
    x[:, 0] = 0.0
    assert "[0]" in analysis.check_silence(x, SR, -80.0).message


def test_silence_check_can_be_switched_off_for_a_rig_that_should_be_silent():
    z = signals.silence(SR, 0.2)
    assert analysis.safety_findings(z, SR) != []
    assert analysis.safety_findings(z, SR, silence_threshold_dbfs=None) == []


def test_silence_window_longer_than_the_signal_is_refused():
    with pytest.raises(ValueError, match="does not fit"):
        analysis.check_silence(signals.sine(SR, 0.1, 440), SR, -80.0, window_s=1.0)


# --------------------------------------------------------------------------- #
# Delay
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize("shift", [0, 1, 37, 4800, 17999])
def test_a_known_shift_is_recovered_exactly(shift):
    x = signals.pink_noise(SR, 1.0, -6.0)
    peak = analysis.estimate_delay(x, delayed(x, shift))
    assert peak.lag_samples == shift
    assert peak.gain == pytest.approx(1.0, abs=0.02)


def test_a_signal_that_leads_gives_a_negative_lag():
    x = signals.pink_noise(SR, 1.0, -6.0)
    assert analysis.estimate_delay(delayed(x, 100), x).lag_samples == -100


def test_polarity_inversion_is_found_as_negative_correlation():
    x = signals.pink_noise(SR, 0.5)
    peak = analysis.estimate_delay(x, -delayed(x, 50))
    assert peak.lag_samples == 50 and peak.gain == pytest.approx(-1.0, abs=0.02)


def test_an_echo_at_375_ms_is_found_alongside_the_direct_sound():
    x = signals.pink_noise(SR, 2.0, -12.0)
    echo = round(0.375 * SR)
    wet = x + gain_db(delayed(x, echo), -6.0)
    peaks = analysis.find_delays(x, wet, max_peaks=5, max_lag_samples=SR)
    assert [p.lag_samples for p in peaks] == [0, echo]
    assert [p.gain for p in peaks] == pytest.approx([1.0, 0.5], abs=0.02)  # -6 dB is 0.501


def test_the_latency_is_the_earliest_path_whichever_path_is_louder():
    """The strongest path is a matter of balance: an echo louder than the dry
    signal is the strongest, and a turn of the mix makes the dry the strongest
    again. electric-delay's reference held its delay to the echo's 19440
    samples that way, and failed on delay alone at a Dry/Wet of 0.55 instead
    of 0.61 (#143). The earliest path is where it was either way."""
    x = signals.pink_noise(SR, 2.0, -12.0)
    echo = round(0.375 * SR)
    dry_louder = x + gain_db(delayed(x, echo), -2.0)
    echo_louder = gain_db(x, -2.0) + delayed(x, echo)
    assert analysis.estimate_delay(x, dry_louder).lag_samples == 0
    assert analysis.estimate_delay(x, echo_louder).lag_samples == echo  # the hazard
    for wet in (dry_louder, echo_louder):
        peak = analysis.estimate_latency(x, wet, max_lag_samples=SR)
        assert peak.lag_samples == 0


def test_the_earliest_path_may_be_the_weakest_over_the_floor():
    # A dry signal 18 dB under an echo is a tenth of it and more, and is still
    # the first through the chain.
    x = signals.pink_noise(SR, 2.0, -12.0)
    wet = gain_db(x, -18.0) + delayed(x, 9000) + gain_db(delayed(x, 4000), -6.0)
    assert analysis.estimate_latency(x, wet).lag_samples == 0


def test_a_path_under_the_floor_is_not_the_first():
    # 26 dB down is under a tenth: noise-sized next to the path it precedes.
    x = signals.pink_noise(SR, 2.0, -12.0)
    wet = gain_db(x, -26.0) + delayed(x, 1000)
    assert analysis.estimate_latency(x, wet).lag_samples == 1000


def test_the_latency_passes_over_a_weaker_negative_lag():
    # Nothing comes out of a chain before it goes in: a peak at a negative lag
    # under the strongest is leakage of the estimate, not a path.
    x = signals.pink_noise(SR, 1.0, -6.0)
    ref = delayed(x, 100)
    test = gain_db(x, -6.0) + delayed(x, 300)   # -100 at 0.5, +200 at 1.0
    assert analysis.estimate_latency(ref, test).lag_samples == 200


def test_with_the_strongest_at_a_negative_lag_the_latency_is_that_peak():
    # A fully shifted octave has no path at all; the number is then the one
    # `estimate_delay` gives, and a peak at 0 or later over the floor does not
    # replace it (review of PR #237).
    x = signals.pink_noise(SR, 1.0, -6.0)
    peak = analysis.estimate_latency(delayed(x, 100), x)
    assert peak.lag_samples == -100 and peak.gain == pytest.approx(1.0, abs=0.02)
    test = x + gain_db(delayed(x, 300), -10.0)  # -100 at 1.0, +200 at 0.32
    assert analysis.estimate_latency(delayed(x, 100), test).lag_samples == -100


def _sweep_and_octave(semitones_ratio):
    """The references' 5 s log sweep and a pitch-shifted copy of it, made by
    scaling the sweep's analytic phase: 2 for an octave up, 0.5 for down."""
    x = signals.log_sweep(SR, 5.0, 20.0, 20000.0, level_dbfs=-20.0).reshape(-1)
    n = len(x)
    spectrum = np.fft.fft(x)
    h = np.zeros(n)
    h[0] = 1
    h[1:n // 2] = 2
    h[n // 2] = 1
    analytic = np.fft.ifft(spectrum * h)
    shifted = np.abs(analytic) * np.sin(semitones_ratio * np.unwrap(np.angle(analytic)))
    band = np.fft.rfft(shifted)
    band[np.fft.rfftfreq(n, 1 / SR) > 20000] = 0
    return x, np.fft.irfft(band, n)


OCTAVE_SECONDS = 5.0 * math.log(2) / math.log(1000.0)  # 0.502 s: a log sweep's octave


def test_a_fully_wet_octave_up_into_a_reverb_holds_the_strongest_peak():
    """The review of PR #237: electric-octave's octave and string-machine's
    are a shifter fully wet into a reverb. The octave up peaks at a negative
    lag, and the reverb's tail spreads the correlation past lag 0; looking
    for the first peak at 0 or later found the tail, at a lag set by its
    decay (14 samples in this one), where the strongest stays put."""
    x, up = _sweep_and_octave(2.0)
    latency = 3421
    up = delayed(up, latency)
    rng = np.random.default_rng(3)
    length = int(SR * 1.5)
    tail = rng.standard_normal(length) * 10 ** (-3 * np.arange(length) / length) * 0.2
    tail[0] = 1.0
    size = 1 << (len(up) + length - 1).bit_length()
    wet = np.fft.irfft(np.fft.rfft(up, size) * np.fft.rfft(tail, size), size)[:len(up)]
    strongest = analysis.estimate_delay(x, wet)
    assert strongest.lag_samples == pytest.approx(-round(OCTAVE_SECONDS * SR) + latency, abs=5)
    found = analysis.find_latency(x, wet)
    assert any(p.lag_samples >= 0 and abs(p.gain) >= 0.1 * abs(strongest.gain)
               for p in analysis.find_delays(x, wet, max_peaks=10 ** 6)), "the tail must reach the floor"
    assert found.peak == strongest


def test_a_fully_wet_octave_down_reads_as_a_positive_lag():
    # The other side of the same arithmetic, documented rather than mended:
    # an octave down is the sweep an octave's time earlier, so its strongest
    # peak is at a positive lag and is taken for a latency.
    x, down = _sweep_and_octave(0.5)
    assert analysis.estimate_latency(x, down).lag_samples == pytest.approx(
        round(OCTAVE_SECONDS * SR), abs=5)


def test_the_latency_says_how_near_it_came_to_another_answer():
    x = signals.pink_noise(SR, 2.0, -12.0)
    clear = analysis.find_latency(x, gain_db(x, -2.0) + delayed(x, 9000))
    assert clear.peak.lag_samples == 0 and clear.near_floor() == []
    assert clear.ratio == pytest.approx(0.79, abs=0.02)

    # The dry 16 dB under the echo: chosen, but at 0.16 of the strongest.
    close = analysis.find_latency(x, gain_db(x, -16.0) + delayed(x, 9000))
    assert close.peak.lag_samples == 0
    assert any("near the floor" in why for why in close.near_floor())

    # A dry 22 dB under it is not chosen, but sits under the floor.
    under = analysis.find_latency(x, gain_db(x, -22.0) + delayed(x, 9000))
    assert under.peak.lag_samples == 9000 and under.earlier == pytest.approx(0.079, abs=0.01)
    assert any("an earlier peak" in why for why in under.near_floor())

    # A negative lag close behind the strongest could take the answer over.
    rival = analysis.find_latency(delayed(x, 100), x + gain_db(delayed(x, 300), -1.0))
    assert rival.peak.lag_samples == -100 and rival.rival == pytest.approx(0.89, abs=0.02)
    assert any("overtaking" in why for why in rival.near_floor())


def test_the_latency_of_silence_raises_as_the_delay_does():
    with pytest.raises(ValueError, match="no correlation"):
        analysis.estimate_latency(signals.pink_noise(SR, 0.1), signals.silence(SR, 0.1))
    with pytest.raises(ValueError, match="shorter than half"):
        analysis.estimate_latency(signals.pink_noise(SR, 1.0), signals.pink_noise(SR, 0.1))
    with pytest.raises(ValueError, match="mono"):
        analysis.estimate_latency(signals.pink_noise(SR, 0.1, channels=2), signals.pink_noise(SR, 0.1))


def test_find_delays_works_on_a_sweep_stimulus_too():
    x = signals.log_sweep(SR, 1.0)
    assert analysis.estimate_delay(x, delayed(x, 321)).lag_samples == 321


def test_max_lag_restricts_the_search():
    x = signals.pink_noise(SR, 1.0)
    peaks = analysis.find_delays(x, delayed(x, 5000), max_lag_samples=100, max_peaks=3)
    assert all(abs(p.lag_samples) <= 100 for p in peaks)
    assert analysis.estimate_delay(x, delayed(x, 5000), max_lag_samples=6000).lag_samples == 5000


def test_a_delay_beyond_half_the_signal_is_not_searched():
    # Documented limit: with under half the reference overlapping, the gain
    # correction would amplify noise, so those lags are excluded.
    x = signals.pink_noise(SR, 1.0)
    assert all(p.lag_samples != 30000 for p in analysis.find_delays(x, delayed(x, 30000), max_peaks=5))


def test_correlating_against_silence_raises_instead_of_reporting_lag_zero():
    with pytest.raises(ValueError, match="no correlation"):
        analysis.estimate_delay(signals.pink_noise(SR, 0.1), signals.silence(SR, 0.1))


def test_delay_functions_refuse_multichannel_input():
    with pytest.raises(ValueError, match="mono"):
        analysis.estimate_delay(signals.pink_noise(SR, 0.1, channels=2), signals.pink_noise(SR, 0.1))


# --------------------------------------------------------------------------- #
# Null test
# --------------------------------------------------------------------------- #

def test_identical_signals_null_to_silence():
    x = signals.pink_noise(SR, 0.5, -12.0, channels=2)
    result = analysis.null_test(x, x.copy())
    assert result.residual_dbfs == -math.inf
    assert result.null_depth_db == math.inf
    assert result.compared_frames == len(x)


def test_a_one_db_gain_difference_leaves_the_expected_residual():
    x = signals.pink_noise(SR, 1.0, -6.0)
    result = analysis.null_test(x, gain_db(x, -1.0))
    # residual = x * (1 - 10^(-1/20)), so it sits 20*log10(0.1087) = -19.27 dB below x.
    expected_depth = -20 * math.log10(1 - 10 ** (-1 / 20))
    assert result.null_depth_db == pytest.approx(expected_depth, abs=1e-6)
    assert result.residual_dbfs == pytest.approx(analysis.rms_dbfs(x) - expected_depth, abs=1e-6)
    assert expected_depth == pytest.approx(19.27, abs=0.01)


def test_residual_is_measured_in_dbfs_not_relative_to_the_signal():
    # The same relative error on a quiet signal is a lower absolute residual.
    loud = signals.pink_noise(SR, 0.5, -6.0)
    quiet = gain_db(loud, -30.0)
    a = analysis.null_test(loud, gain_db(loud, -1.0))
    b = analysis.null_test(quiet, gain_db(quiet, -1.0))
    assert b.residual_dbfs == pytest.approx(a.residual_dbfs - 30.0, abs=1e-6)
    assert b.null_depth_db == pytest.approx(a.null_depth_db, abs=1e-6)


def test_unaligned_null_of_a_delayed_copy_is_poor_and_aligned_is_perfect():
    x = signals.pink_noise(SR, 1.0, -12.0)
    y = delayed(x, 240)
    assert analysis.null_test(x, y).null_depth_db < 10
    aligned = analysis.null_test(x, y, align=True)
    assert aligned.lag_samples == 240
    assert aligned.compared_frames == len(x) - 240
    assert aligned.residual_dbfs == -math.inf


def test_alignment_corrects_time_but_leaves_a_gain_difference_in_the_residual():
    x = signals.pink_noise(SR, 1.0, -12.0)
    result = analysis.null_test(x, gain_db(delayed(x, 77), -1.0), align=True)
    assert result.lag_samples == 77
    assert result.null_depth_db == pytest.approx(-20 * math.log10(1 - 10 ** (-1 / 20)), abs=1e-6)


def test_alignment_works_when_the_test_signal_leads():
    x = signals.pink_noise(SR, 0.5, -12.0)
    result = analysis.null_test(delayed(x, 90), x, align=True)
    assert result.lag_samples == -90
    assert result.residual_dbfs == -math.inf


def test_mismatched_lengths_are_refused_unless_aligning():
    x = signals.pink_noise(SR, 0.5)
    with pytest.raises(ValueError, match="lengths differ"):
        analysis.null_test(x, x[:-10])
    assert analysis.null_test(x, x[:-10], align=True).compared_frames == len(x) - 10


def test_mismatched_channel_counts_are_refused():
    with pytest.raises(ValueError, match="channel"):
        analysis.null_test(signals.pink_noise(SR, 0.1, channels=2), signals.pink_noise(SR, 0.1))


# --------------------------------------------------------------------------- #
# Frequency response
# --------------------------------------------------------------------------- #

def test_a_peaking_eq_of_plus_six_db_at_one_khz_is_measured():
    stimulus = signals.pink_noise(SR, 10.0, -12.0)[:, 0]
    b, a = peaking_eq_coefficients(SR, 1000.0, 6.0, q=1.0)
    response = apply_biquad(stimulus, b, a)
    probes = [1000.0, 100.0, 10000.0, 500.0, 2000.0]
    points = analysis.frequency_response(stimulus, response, SR, probes)
    by_freq = {p.frequency_hz: p for p in points}

    assert by_freq[1000.0].gain_db == pytest.approx(6.0, abs=0.1)
    assert abs(by_freq[100.0].gain_db) < 0.5        # far away: ~0 dB
    assert abs(by_freq[10000.0].gain_db) < 0.5
    # And the shoulders agree with the filter's own closed-form response.
    for f in probes:
        assert by_freq[f].gain_db == pytest.approx(biquad_magnitude_db(b, a, f, SR), abs=0.15)
    assert all(p.coherence > 0.99 for p in points)


def test_a_pure_gain_change_is_measured_everywhere_in_the_stimulus_band():
    stimulus = signals.pink_noise(SR, 5.0)[:, 0]
    points = analysis.frequency_response(stimulus, gain_db(stimulus, -9.0), SR, [100, 1000, 10000])
    assert [p.gain_db for p in points] == pytest.approx([-9.0] * 3, abs=1e-6)


def test_uncorrelated_noise_at_the_output_averages_away_and_shows_as_low_coherence():
    stimulus = signals.pink_noise(SR, 10.0, seed=1)[:, 0]
    noisy = stimulus + 0.5 * signals.pink_noise(SR, 10.0, seed=2)[:, 0]  # SNR about 6 dB
    clean_point = analysis.frequency_response(stimulus, stimulus, SR, [1000])[0]
    noisy_point = analysis.frequency_response(stimulus, noisy, SR, [1000])[0]
    assert clean_point.coherence == pytest.approx(1.0)
    assert 0.5 < noisy_point.coherence < 0.95
    assert noisy_point.gain_db == pytest.approx(0.0, abs=0.5)  # H1 stays unbiased by output noise


def test_a_frequency_the_stimulus_never_contained_is_not_measured_rather_than_invented():
    stimulus = signals.sine(SR, 5.0, 1000.0)[:, 0] + 1e-3 * signals.pink_noise(SR, 5.0)[:, 0]
    # Remove everything above 2 kHz from the stimulus so there is truly nothing there.
    spectrum = np.fft.rfft(stimulus)
    spectrum[np.fft.rfftfreq(len(stimulus), 1 / SR) > 2000] = 0
    stimulus = np.fft.irfft(spectrum, len(stimulus))
    point = analysis.frequency_response(stimulus, stimulus, SR, [10000])[0]
    assert math.isnan(point.gain_db) and point.coherence == 0.0


@pytest.mark.parametrize("kwargs,match", [
    (dict(frequencies_hz=[30000]), "within"),
    (dict(frequencies_hz=[]), "within"),
    (dict(frequencies_hz=[1000], segment_length=1 << 20), "too short"),
])
def test_frequency_response_refuses_unmeasurable_requests(kwargs, match):
    x = signals.pink_noise(SR, 2.0)[:, 0]
    with pytest.raises(ValueError, match=match):
        analysis.frequency_response(x, x, SR, **kwargs)


def test_frequency_response_refuses_mismatched_lengths():
    x = signals.pink_noise(SR, 2.0)[:, 0]
    with pytest.raises(ValueError, match="length"):
        analysis.frequency_response(x, x[:-1], SR, [1000])


# --------------------------------------------------------------------------- #
# Nonlinearity
# --------------------------------------------------------------------------- #

def squared(x, a):
    """x + a*x**2, whose harmonics have a closed form.

    For x = A sin(t) the result is a*A^2/2 of DC, A at the fundamental,
    a*A^2/2 at the second harmonic, and nothing above it. So THD is a*A/2, and
    the DC — which belongs to no harmonic — is what `noise_percent` should pick
    up.
    """
    return x + a * x ** 2


def cubed(x, b):
    """x + b*x**3: third order, no DC and no even harmonics.

    sin^3 = (3 sin - sin 3)/4, so the fundamental becomes A + 3bA^3/4 and the
    third harmonic bA^3/4. Used where the DC of a squared term would land in
    `noise_percent` and blunt the assertion.
    """
    return x + b * x ** 3


def test_an_undistorted_sine_has_no_harmonics_and_reads_its_rms_level():
    x = signals.sine(SR, 1.0, 220.0, level_dbfs=-6.0)[:, 0]
    h = analysis.harmonic_distortion(x, SR, 220.0)
    assert h.fundamental_dbfs == pytest.approx(-9.01, abs=0.01), "peak -6 dBFS is -9.01 RMS"
    assert h.thd_percent < 0.01
    assert h.noise_percent < 0.01
    assert len(h.harmonic_dbfs) == 4, "harmonics 2..5"


def test_a_known_second_order_distortion_is_measured_and_its_dc_shows_as_noise():
    amplitude, a = 0.5, 0.16  # THD = a*A/2 = 4 %, the figure NAM measured
    x = signals.sine(SR, 1.0, 220.0, level_dbfs=20 * math.log10(amplitude))[:, 0]
    h = analysis.harmonic_distortion(squared(x, a), SR, 220.0)
    assert h.thd_percent == pytest.approx(4.0, rel=0.01)
    # DC is a*A^2/2 = 0.02, which against an RMS fundamental of A/sqrt(2) is
    # 0.02*sqrt(2)/0.5 = 5.66 %.
    assert h.noise_percent == pytest.approx(5.66, rel=0.02)
    assert h.harmonic_dbfs[0] > h.harmonic_dbfs[1] + 40, "second harmonic only"


def test_a_known_third_order_distortion_is_measured_with_nothing_left_over():
    amplitude, b = 0.5, 1.0
    x = signals.sine(SR, 1.0, 220.0, level_dbfs=20 * math.log10(amplitude))[:, 0]
    h = analysis.harmonic_distortion(cubed(x, b), SR, 220.0)
    third = b * amplitude ** 3 / 4
    first = amplitude + 3 * b * amplitude ** 3 / 4
    assert h.thd_percent == pytest.approx(100 * third / first, rel=0.01)
    assert h.noise_percent < 0.05, "an odd-order nonlinearity adds no DC"
    assert h.harmonic_dbfs[1] > h.harmonic_dbfs[0] + 40, "third harmonic, not second"


def test_a_linear_filter_is_not_mistaken_for_distortion():
    """The check has to separate "changed the tone" from "added harmonics", or
    every EQ in the chain would read as an amp doing its job."""
    x = signals.sine(SR, 1.0, 220.0, level_dbfs=-6.0)[:, 0]
    b, a = peaking_eq_coefficients(SR, 440.0, 12.0, 1.0)
    h = analysis.harmonic_distortion(apply_biquad(x, b, a), SR, 220.0)
    assert h.thd_percent < 0.1, "a boost at the second harmonic is still linear"


def test_a_sine_at_the_wrong_frequency_shows_as_noise_not_as_distortion():
    """`thd_percent` on a response whose fundamental is not there would be a
    large number about nothing; `noise_percent` is what says so."""
    x = signals.sine(SR, 1.0, 1000.0, level_dbfs=-6.0)[:, 0]
    h = analysis.harmonic_distortion(x, SR, 220.0)
    assert h.noise_percent > 1000


def test_harmonics_above_nyquist_are_refused_rather_than_folded():
    x = signals.sine(SR, 1.0, 5000.0)[:, 0]
    with pytest.raises(ValueError, match="fold back"):
        analysis.harmonic_distortion(x, SR, 5000.0)


def test_a_signal_too_short_to_separate_the_harmonics_is_refused():
    x = signals.sine(SR, 0.03, 220.0)[:, 0]
    with pytest.raises(ValueError, match="per bin"):
        analysis.harmonic_distortion(x, SR, 220.0)


def test_a_non_finite_signal_is_refused_rather_than_measured_as_nan():
    """Returning NaN figures would be worse than raising: every threshold a
    caller compares them against answers False, so a blown-up plugin reads as a
    clean one."""
    x = signals.sine(SR, 1.0, 220.0)[:, 0]
    x[1000] = np.nan
    with pytest.raises(ValueError, match="not finite"):
        analysis.harmonic_distortion(x, SR, 220.0)


def test_silence_is_refused_rather_than_measured():
    with pytest.raises(ValueError, match="digitally silent"):
        analysis.harmonic_distortion(signals.silence(SR, 1.0)[:, 0], SR, 220.0)


def test_a_stuck_dc_output_shows_as_noise_rather_than_as_distortion():
    """It has power, but none of it where it was asked for. Measured, not
    refused: windowing leaves a rounding-sized amount of energy in every bin, so
    the fundamental is never exactly zero and the ratio stays finite."""
    h = analysis.harmonic_distortion(np.full(SR, 0.5), SR, 220.0)
    assert h.noise_percent > 1e6


@pytest.mark.parametrize("kwargs, match", [
    ({"harmonics": 1}, "at least 2"),
    ({"fundamental_hz": 0.0}, "between 0 and Nyquist"),
])
def test_harmonic_distortion_refuses_unmeasurable_requests(kwargs, match):
    call = {"fundamental_hz": 220.0, **kwargs}
    with pytest.raises(ValueError, match=match):
        analysis.harmonic_distortion(
            signals.sine(SR, 1.0, 220.0)[:, 0], SR, call.pop("fundamental_hz"), **call
        )


def test_harmonic_distortion_refuses_multichannel_input():
    """Reducing a stereo pair here would average two different distortions."""
    with pytest.raises(ValueError, match="must be mono"):
        analysis.harmonic_distortion(signals.sine(SR, 1.0, 220.0, channels=2), SR, 220.0)


# --------------------------------------------------------------------------- #
# Band energies
# --------------------------------------------------------------------------- #

def test_a_sine_lands_in_its_band_at_its_rms_level_and_nowhere_else():
    x = signals.sine(SR, 2.0, 1000.0, level_dbfs=-6.0)
    bands = analysis.band_energies(x, SR)
    in_band = [b for b in bands if b.low_hz <= 1000 < b.high_hz]
    assert len(in_band) == 1
    assert in_band[0].level_dbfs == pytest.approx(analysis.rms_dbfs(x), abs=0.01)
    assert all(b.level_dbfs < -70 for b in bands if b is not in_band[0])


def test_sum_of_band_energies_matches_the_signals_power():
    x = signals.pink_noise(SR, 4.0, -12.0, channels=2)
    bands = analysis.band_energies(x, SR, edges_hz=[0.0, 100.0, 1000.0, 10000.0, 24000.0])
    total = 10 * math.log10(sum(10 ** (b.level_dbfs / 10) for b in bands))
    # Not exact: the Hann window weights a finite stretch of pink noise unevenly,
    # and nearly all its energy is in the lowest few bins. 0.3 dB catches a
    # scaling error (a missing factor of 2 is 3 dB) without chasing that.
    assert total == pytest.approx(analysis.rms_dbfs(x), abs=0.3)


def test_pink_noise_has_equal_energy_in_each_octave_band():
    octaves = [125, 250, 500, 1000, 2000, 4000, 8000]
    bands = analysis.band_energies(signals.pink_noise(SR, 8.0), SR, edges_hz=octaves)
    levels = [b.level_dbfs for b in bands]
    assert max(levels) - min(levels) < 0.5


def test_band_differences_show_a_tone_change_in_the_right_band_only():
    stimulus = signals.pink_noise(SR, 8.0, -12.0)[:, 0]
    b, a = peaking_eq_coefficients(SR, 1000.0, 6.0, q=0.7)
    boosted = apply_biquad(stimulus, b, a)
    ref = analysis.band_energies(stimulus, SR)
    diffs = analysis.band_differences_db(ref, analysis.band_energies(boosted, SR))
    middle = [i for i, band in enumerate(ref) if band.low_hz <= 1000 < band.high_hz][0]
    assert diffs[middle] > 3.0
    assert abs(diffs[0]) < 1.0 and abs(diffs[-1]) < 1.0


def test_band_differences_handle_silent_bands_and_mismatched_layouts():
    silent = analysis.band_energies(signals.silence(SR, 0.5), SR)
    loud = analysis.band_energies(signals.pink_noise(SR, 0.5), SR)
    assert analysis.band_differences_db(silent, silent) == [0.0] * len(silent)  # not NaN
    assert analysis.band_differences_db(silent, loud) == [math.inf] * len(silent)
    with pytest.raises(ValueError, match="layouts"):
        analysis.band_differences_db(loud, analysis.band_energies(signals.pink_noise(SR, 0.5), SR, edges_hz=[100, 200]))


def test_band_edges_beyond_nyquist_or_out_of_order_are_refused():
    x = signals.pink_noise(SR, 0.2)
    with pytest.raises(ValueError):
        analysis.band_energies(x, SR, edges_hz=[100, 30000])
    with pytest.raises(ValueError):
        analysis.band_energies(x, SR, edges_hz=[1000, 100])


def test_a_test_signal_shorter_than_half_the_reference_says_so_not_silence():
    """Less than half the reference can never overlap it, so no lag is searched;
    the old message blamed a silent signal for what was a matter of length."""
    ref = signals.pink_noise(SR, 1.0)
    short = signals.pink_noise(SR, 20000 / SR)
    assert len(ref) == 48000 and len(short) == 20000
    with pytest.raises(ValueError, match="shorter than half the reference, so no lag could be searched"):
        analysis.estimate_delay(ref, short)
    # Searched, and silent: the message that blames silence is still the one for that.
    with pytest.raises(ValueError, match="is either one silent"):
        analysis.estimate_delay(ref, signals.silence(SR, 0.6))


def test_the_mono_error_still_blames_the_reference_first():
    both = signals.pink_noise(SR, 0.1, channels=2)
    with pytest.raises(ValueError, match="reference must be mono"):
        analysis.estimate_delay(both, both)


def test_half_the_reference_is_enough_to_search():
    ref = signals.pink_noise(SR, 1.0)
    assert analysis.estimate_delay(ref, ref[:24000]).lag_samples == 0


# --------------------------------------------------------------------------- #
# Left against right (the mono-to-stereo question)
# --------------------------------------------------------------------------- #

def test_a_centred_mono_signal_is_balanced_and_fully_correlated():
    centred = signals.log_sweep(SR, 0.5, level_dbfs=-20.0, channels=2)
    found = analysis.channel_balance(centred)
    assert found.left_dbfs == pytest.approx(found.right_dbfs, abs=1e-9)
    assert found.correlation == pytest.approx(1.0, abs=1e-9)


def test_a_silent_right_channel_has_no_level_and_no_correlation():
    left_only = signals.log_sweep(SR, 0.5, level_dbfs=-20.0, channels=2)
    left_only[:, 1] = 0.0
    found = analysis.channel_balance(left_only)
    assert found.right_dbfs == float("-inf")
    assert found.correlation is None
    # The whole-signal RMS this replaces for the question: only 3 dB down.
    assert analysis.rms_dbfs(left_only) == pytest.approx(found.left_dbfs - 10 * math.log10(2), abs=1e-9)


def test_an_inverted_right_channel_correlates_at_minus_one():
    inverted = signals.log_sweep(SR, 0.5, level_dbfs=-20.0, channels=2)
    inverted[:, 1] *= -0.5
    found = analysis.channel_balance(inverted)
    assert found.correlation == pytest.approx(-1.0, abs=1e-9)
    assert found.left_dbfs - found.right_dbfs == pytest.approx(20 * math.log10(2), abs=1e-9)


def test_channel_balance_refuses_anything_but_stereo():
    with pytest.raises(ValueError, match="stereo"):
        analysis.channel_balance(signals.sine(SR, 0.1, 440.0, channels=1))
