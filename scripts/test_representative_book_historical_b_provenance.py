#!/usr/bin/env python3
"""Source-free tests for historical B physical replay and loss projection."""

from __future__ import annotations

from copy import deepcopy
import unittest

from probe_representative_book_historical_b_provenance import (
    B_REVISION,
    EvidenceError,
    aggregate,
    by_occurrence,
    classify,
    classify_lemma_residuals,
    provider_state,
    replay_fidelity,
    tag_form,
    unique_to_absent_anchor_losses,
    unique_to_absent_surface_losses,
    validate_provider_hypotheses,
    verified_memo_sources,
)


class HistoricalBProvenanceTests(unittest.TestCase):
    def setUp(self) -> None:
        # UTF-16 locations 0:5, 5:2 (non-BMP), 7:8 (line-wrap).
        self.case = {
            "document": {
                "documentID": "synthetic",
                "language": "de",
                "sourceSHA256": "synthetic-source-sha",
                "sampledTextSHA256": "synthetic-sample-sha",
                "occurrences": [
                    {"sampledUnitIndex": 0, "utf16Location": 0, "utf16Length": 5,
                     "surface": "walks"},
                    {"sampledUnitIndex": 0, "utf16Location": 5, "utf16Length": 2,
                     "surface": "😀"},
                ],
            },
            "texts": ["walks😀rü-\ncken"],
            "exports": {"A": {"records": []}, "B": {"records": []}},
        }
        spans = ((0, 5, "walks"), (5, 2, "😀"), (7, 8, "rücken"))
        unavailable = {"lemma": "word", "partOfSpeech": "unknown",
                       "source": "appleNaturalLanguage", "confidence": "unavailable"}
        for start, length, surface in spans:
            row = {
                "sampledUnitIndex": 0,
                "utf16Location": start,
                "utf16Length": length,
                "surface": surface,
                "physicalOccurrenceID": f"u0:{start}:{length}",
                "anchorKey": "anchor|de|lemma|walking" if start == 5
                else f"anchor|de|surface|{start}",
                "finalLexicalKey": "lex|emoji" if start == 5 else None,
                "analyses": [unavailable],
            }
            self.case["exports"]["B"]["records"].append(row)
            self.case["exports"]["A"]["records"].append({
                **row, "finalLexicalKey": "lex|a" if start in (0, 7) else "lex|emoji",
            })

        unresolved = {"value": "", "state": "unresolved", "source": None}
        resolved = {"value": "", "state": "resolved", "source": "naturalLanguage"}
        self.output = {
            "schemaVersion": 2,
            "checkpointRevision": B_REVISION,
            "sourceSHA256": self.case["document"]["sourceSHA256"],
            "sampledTextSHA256": self.case["document"]["sampledTextSHA256"],
            "records": [
                {k: row[k] for k in (
                    "sampledUnitIndex", "utf16Location", "utf16Length", "surface", "anchorKey"
                )} for row in self.case["exports"]["B"]["records"]
            ],
            "observations": [
                {"unitIndex": 0, "utf16Location": 0, "utf16Length": 5,
                 "surface": "walks", "branch": "isolatedFallback",
                 "contextualResolution": unresolved, "memoHit": False,
                 "isolatedResolution": unresolved, "finalResolution": unresolved},
                {"unitIndex": 0, "utf16Location": 5, "utf16Length": 2,
                 "surface": "😀", "branch": "contextualResolved",
                 "contextualResolution": resolved, "memoHit": False,
                 "isolatedResolution": None, "finalResolution": resolved},
                {"unitIndex": 0, "utf16Location": 7, "utf16Length": 8,
                 "surface": "rücken", "branch": "lineWrap",
                 "contextualResolution": None, "memoHit": False,
                 "isolatedResolution": unresolved,
                 "hyphenatedResolution": resolved, "finalResolution": unresolved},
            ],
            "posObservations": [
                {"unitIndex": 0, "utf16Location": start, "utf16Length": length,
                 "surface": surface, "appleHypotheses": None if start == 7 else {},
                 "analyses": [{**unavailable, "features": []}]}
                for start, length, surface in spans
            ],
        }

    def test_replay_uses_full_export_beyond_selected_frame(self) -> None:
        frozen, traces = replay_fidelity(self.case, self.output)
        self.assertEqual(len(frozen), 3)
        self.assertEqual(len(traces), 3)
        self.assertEqual(len(self.case["document"]["occurrences"]), 2)
        self.assertEqual(traces[(0, 7, 8)]["branch"], "lineWrap")

    def test_surface_losses_use_selected_frame_with_exact_a_b_keys(self) -> None:
        frozen = by_occurrence(self.case["exports"]["B"]["records"])
        losses, counts = unique_to_absent_surface_losses(self.case, frozen)
        self.assertEqual(losses, {(0, 0, 5)})
        self.assertEqual(counts, {"uniqueToAbsent": 1, "surface": 1})
        losses_by_anchor, _ = unique_to_absent_anchor_losses(self.case, frozen)
        self.assertEqual(losses_by_anchor, {"surface": {(0, 0, 5)}, "lemma": set()})

    def test_duplicate_a_record_is_rejected(self) -> None:
        self.case["exports"]["A"]["records"].append(
            deepcopy(self.case["exports"]["A"]["records"][0])
        )
        with self.assertRaisesRegex(EvidenceError, "duplicate or invalid"):
            unique_to_absent_surface_losses(
                self.case, by_occurrence(self.case["exports"]["B"]["records"])
            )

    def test_replay_rejects_missing_or_duplicate_trace(self) -> None:
        self.output["observations"].pop()
        with self.assertRaisesRegex(EvidenceError, "membership drift"):
            replay_fidelity(self.case, self.output)
        self.output["observations"].append(deepcopy(self.output["observations"][0]))
        with self.assertRaisesRegex(EvidenceError, "duplicate or invalid"):
            replay_fidelity(self.case, self.output)

    def test_replay_rejects_anchor_drift_even_with_same_surface(self) -> None:
        self.output["records"][0]["anchorKey"] = "anchor|de|lemma|changed"
        with self.assertRaisesRegex(EvidenceError, "anchor fidelity mismatch"):
            replay_fidelity(self.case, self.output)

    def test_replay_rejects_provenance_drift(self) -> None:
        self.output["sampledTextSHA256"] = "changed"
        with self.assertRaisesRegex(EvidenceError, "source provenance mismatch"):
            replay_fidelity(self.case, self.output)

    def test_replay_rejects_pos_drift_or_missing_pos_trace(self) -> None:
        self.output["posObservations"][0]["analyses"][0]["partOfSpeech"] = "noun"
        with self.assertRaisesRegex(EvidenceError, "POS/analysis fidelity mismatch"):
            replay_fidelity(self.case, self.output)
        self.output["posObservations"].pop()
        with self.assertRaisesRegex(EvidenceError, "membership drift"):
            replay_fidelity(self.case, self.output)

    def test_provider_hypotheses_recheck_archived_confidence_thresholds(self) -> None:
        pos = {"appleHypotheses": {"Noun": 0.77, "Verb": 0.12},
               "analyses": [
                   {"source": "appleNaturalLanguage", "partOfSpeech": "noun",
                    "confidence": "usable", "rawScore": 0.77},
                   {"source": "appleNaturalLanguage", "partOfSpeech": "verb",
                    "confidence": "insufficient", "rawScore": 0.12},
               ]}
        validate_provider_hypotheses(pos)
        self.assertEqual(provider_state(pos), "usableKnownPOS")
        pos["appleHypotheses"]["Verb"] = 0.60
        self.assertEqual(provider_state(pos), "insufficientMargin")
        with self.assertRaisesRegex(EvidenceError, "score/classification mismatch"):
            validate_provider_hypotheses(pos)
        pos["appleHypotheses"]["Verb"] = 0.12
        pos["analyses"][0]["partOfSpeech"] = "adjective"
        with self.assertRaisesRegex(EvidenceError, "score/classification mismatch"):
            validate_provider_hypotheses(pos)
        pos["analyses"][0]["partOfSpeech"] = "noun"
        pos["appleHypotheses"]["Verb"] = float("nan")
        with self.assertRaisesRegex(EvidenceError, "hypotheses malformed"):
            validate_provider_hypotheses(pos)

    def test_resolved_lemma_pos_classification_uses_assigned_children(self) -> None:
        anchor = "anchor|en|lemma|walk"

        def record(part: str, key: str | None) -> dict:
            return {"anchorKey": anchor, "finalLexicalKey": key,
                    "resolutionState": "resolvedSingle", "assessmentIdentityPolicy": "fullInference",
                    "contextFingerprint": "abc123", "analyses": [{
                        "lemma": "walk", "partOfSpeech": part, "confidence": "usable",
                        "source": "appleNaturalLanguage",
                    }]}

        frozen = {
            (0, 0, 4): record("verb", "en|walk|verb|0"),
            (0, 10, 4): record("noun", None),
        }
        pos = {(0, 10, 4): {"appleHypotheses": {"Noun": 0.82},
                              "analyses": frozen[(0, 10, 4)]["analyses"]}}
        detail = classify_lemma_residuals(frozen, pos, {(0, 10, 4)})
        self.assertEqual(detail["childCompatibility"], {
            "resolvedSingle|singleUsablePOSUnsupportedByChildren": 1,
        })
        self.assertEqual(detail["providerScoreStates"], {"usableKnownPOS": 1})

    def test_replay_rejects_malformed_line_wrap(self) -> None:
        self.case["texts"] = ["walks😀rü-\nckan"]
        with self.assertRaisesRegex(EvidenceError, "line-wrap/source span mismatch"):
            replay_fidelity(self.case, self.output)

    def test_replay_accepts_historical_line_wrap_variants(self) -> None:
        for split in ("-\n", "— ", "‑\t", "–\r", "‐ "):
            with self.subTest(split=repr(split)):
                self.case["texts"] = [f"walks😀rü{split}cken"]
                replay_fidelity(self.case, self.output)

    def test_line_wrap_cannot_report_memo_hit(self) -> None:
        self.output["observations"][2]["memoHit"] = True
        with self.assertRaisesRegex(EvidenceError, "line-wrap trace inconsistent"):
            replay_fidelity(self.case, self.output)

    def test_replay_rejects_split_surrogate_pair(self) -> None:
        self.case["texts"] = ["walks😀rü-\ncken"]
        self.case["exports"]["B"]["records"][1]["utf16Length"] = 1
        self.case["exports"]["B"]["records"][1]["physicalOccurrenceID"] = "u0:5:1"
        self.output["records"][1]["utf16Length"] = 1
        self.output["observations"][1]["utf16Length"] = 1
        self.output["posObservations"][1]["utf16Length"] = 1
        with self.assertRaisesRegex(EvidenceError, "surrogate pair"):
            replay_fidelity(self.case, self.output)

    def test_tag_form_classifies_recorded_text_independently_of_resolution(self) -> None:
        self.assertEqual(tag_form("Äpfel", "a\u0308pfel"), "matchingSurface")
        self.assertEqual(tag_form("Walking", "walking"), "matchingSurface")
        self.assertEqual(tag_form("walking", "walk"), "differentWord")
        self.assertEqual(tag_form("walking", None), "missing")
        self.assertEqual(tag_form("walking", "two words"), "notSingleWord")
        self.assertEqual(tag_form("walking", "a" * 41), "notSingleWord")

    def test_memo_origins_follow_isolated_fallback_across_units(self) -> None:
        unresolved = {"value": "walking", "state": "unresolved", "source": None}
        isolated = {
            "surface": "walking", "branch": "isolatedFallback",
            "isolatedResolution": unresolved, "isolatedTaggedLemma": "walking",
        }
        contextual = {
            "surface": "walking", "branch": "contextualResolved",
            "finalResolution": {"value": "walk", "state": "resolved", "source": "naturalLanguage"},
        }
        memo = {"surface": "walking", "branch": "memoHit", "finalResolution": unresolved}
        traces = {(0, 1, 7): isolated, (0, 20, 7): contextual, (1, 0, 7): memo}
        self.assertIs(verified_memo_sources(traces)[(1, 0, 7)], isolated)
        traces[(1, 0, 7)] = {**memo, "finalResolution": contextual["finalResolution"]}
        with self.assertRaisesRegex(EvidenceError, "differs from its isolated seed"):
            verified_memo_sources(traces)
        with self.assertRaisesRegex(EvidenceError, "no isolated seed"):
            verified_memo_sources({(0, 0, 7): memo})

    def test_classify_counts_memo_origin_only_for_selected_losses(self) -> None:
        unresolved = {"value": "walking", "state": "unresolved", "source": None}
        isolated = {
            "surface": "walking", "branch": "isolatedFallback",
            "isolatedResolution": unresolved, "isolatedTaggedLemma": "walking",
            "finalResolution": unresolved,
        }
        memo = {
            "surface": "walking", "branch": "memoHit",
            "contextualTaggedLemma": "walking", "finalResolution": unresolved,
        }
        traces = {(0, 0, 7): isolated, (1, 0, 7): memo}
        case = {"document": {"documentID": "synthetic", "sourceFormat": "epub",
                             "language": "en", "occurrences": [{}, {}]}}
        detail = classify(case, traces, set(traces))
        self.assertEqual(detail["tagForms"], {
            "isolatedFallback|matchingSurface": 1,
            "memoHit|matchingSurface": 1,
        })
        self.assertEqual(detail["memoSeedForms"], {
            "matchingSurface|matchingSurface|unresolved": 1,
        })
        self.assertEqual(classify(case, traces, {(0, 0, 7)})["memoSeedForms"], {})

    def test_aggregate_omits_private_document_identity(self) -> None:
        summary = aggregate([{
            "documentID": "private-document-identity", "frameOccurrences": 2,
            "language": "de", "sourceFormat": "epub",
            "emittedBOccurrences": 3, "surfaceAnchorLosses": 1,
            "uniqueToAbsent": {"uniqueToAbsent": 1, "surface": 1},
            "branches": {"isolatedFallback": 1},
            "resolutionRoutes": {"isolatedFallback|unresolved|none": 1},
            "tagPresence": {"isolatedFallback|missing": 1},
            "tagForms": {"isolatedFallback|missing": 1},
            "memoSeedForms": {},
            "lemmaResidualPOS": {"states": {"unresolved": 1},
                                 "childCompatibility": {"unresolved|noAssignedChild": 1},
                                 "providerScoreStates": {"noHypotheses": 1},
                                 "stateProviderScoreStates": {"unresolved|noHypotheses": 1}},
        }])
        self.assertEqual(summary["verifiedFrameOccurrences"], 2)
        self.assertEqual(summary["verifiedEmittedBOccurrences"], 3)
        self.assertEqual(summary["branchesByLanguage"], {"de": {"isolatedFallback": 1}})
        self.assertEqual(summary["branchesByFormat"], {"epub": {"isolatedFallback": 1}})
        self.assertEqual(summary["tagForms"], {"isolatedFallback|missing": 1})
        self.assertNotIn("private-document-identity", str(summary))


if __name__ == "__main__":
    unittest.main()
