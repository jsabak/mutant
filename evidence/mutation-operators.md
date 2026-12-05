# Mutation operators verification

The fixed catalog fixture supplies the expected result for each trial, independent of the classifier. The native checker uses the installed package outside the checkout.

| Acceptance | Check | Native Windows result |
|---|---|---|
| OP-01 | Invert a visibility assertion and a count assertion | Both detected |
| OP-02 | Exchange two configured products while preserving their contents and count | Detected by the order check and survived the count-only check |
| OP-03 | Use a unique alternative ID in a Playwright assertion | Detected. An absent alternative failed the baseline |
| OP-04 | Replace an allowed string and an allowed boolean, observing each in the browser | Both detected. A replacement already visible before delivery was inconclusive |
| OP-05 | Replace the second argument of a Gauge step and check the remaining source bytes | Detected. The byte comparison lives in the testware unit suite |
| OP-06 | Replay one trial per operator ID, preserve the consumer files, and preserve legacy plan identities | All five replays matched. Consumer hashes were unchanged. The reviewer compared four legacy plans byte-for-byte |

Use the provisioned Gauge and Chromium environment described in the [consumer guide](../docs/CONSUMER.md). Run `python scripts/check_operators.py --python <installed-python> --work <new-directory-outside-checkout> --artifacts <new-artifact-directory>`. The CLI commands, results, and matched control records are retained under the supplied artifact directory. The local Windows run used Python 3.12.4, Gauge 1.6.35, GetGauge 0.5.3, Playwright 1.65.2, and Chromium 159.0.8154.6. Its private log is `.quality/operators-0.3.2/native-windows-final.txt`, with reports under `.quality/operators-0.3.2/windows-final/`.

The independent R2 reviewer reproduced browser evidence for unique, missing, and duplicate selectors and checked the fixes for preexisting display text, swap item member order, and signed integer zero. The supported HTTP fixture contract requires response-dependent final observations. The probe can see a shared transition after delivery, so that text is outside this contract. The reviewer independently perturbed the classifier in a disposable copy and confirmed that tests rejected the resulting false detection.

The first hosted PR run hit the old 330-second process limit for mutmut while the matching push run completed that job. Mutmut now has a 600-second process limit inside the 20-minute assurance job. The mutation scope, per-mutant limits, and pass thresholds are unchanged. [Hosted failure](https://github.com/jsabak/mutant/actions/runs/47566490896/job/145819308447)
