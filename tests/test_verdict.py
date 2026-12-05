from nightbench.verdict import Attempt, Verdict, judge

ok = Attempt(checks_passed=2)
wrong = Attempt(checks_passed=1, failures=["voltage 5.3, expected 5.0 ± 0.02"])
broken = Attempt(error="DeviceTimeout: voltage read timed out")


def test_pass_only_on_first_attempt():
    assert judge([ok], 2)[0] is Verdict.PASS


def test_pass_after_retry_is_flaky_not_pass():
    assert judge([broken, ok], 2)[0] is Verdict.FLAKY
    assert judge([wrong, ok], 2)[0] is Verdict.FLAKY


def test_measured_wrong_is_fail_even_if_other_attempts_errored():
    assert judge([wrong, wrong, wrong], 2)[0] is Verdict.FAIL
    assert judge([broken, wrong, broken], 2)[0] is Verdict.FAIL


def test_only_errors_is_error():
    assert judge([broken, broken], 2)[0] is Verdict.ERROR


def test_nothing_judged_is_inconclusive():
    assert judge([], 0)[0] is Verdict.INCONCLUSIVE
    assert judge([ok], 2, not_run_reason="dry-run")[0] is Verdict.INCONCLUSIVE
    assert judge([Attempt()], 0)[0] is Verdict.INCONCLUSIVE


def test_refused_case_without_checks_is_error_not_inconclusive():
    refused = Attempt(error="InterlockError: VOLT 20 exceeds 12")
    assert judge([refused], 0)[0] is Verdict.ERROR
