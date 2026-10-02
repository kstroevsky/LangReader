#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
import math
from datetime import datetime, timezone
from pathlib import Path

from run_representative_book_checkpoint_exports import harness_sha256


REQUIRED_CONFIRMATORY_CHECKS = {
    "naturalBookCheckpointAnalysis",
    "lexicalReconcilerNLPDegradation",
    "languageRoutingInvariants",
    "controlledCrossFormatParity",
    "assessmentConsequences",
    "performance",
}

REQUIRED_ENDPOINT_IDS = {
    "adr0001-b3-precision-benefit",
    "adr0001-b3-recall-benefit",
    "adr0001-assessment-instability",
    "split-decision-precision",
    "split-decision-wilson-lower",
    "false-merge-noninferiority",
    "predicted-merge-impurity",
    "collision-affected-occurrence-rate",
    "useful-coverage",
    "correct-output-yield-loss",
    "direct-evidence-burden",
    "b-to-c-requested-semantic-parity",
    "c-automatic-quality-noninferiority",
    "routing-invariant-violations",
    "nlp-degradation-forbidden-splits",
    "cross-format-parity",
    "performance-budget",
}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def is_number(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) \
        and math.isfinite(float(value))


def is_positive_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value > 0


def require_frozen_rules(rules: dict) -> None:
    if rules.get("analysisStatus") != "frozen":
        raise ValueError("analysis rules are not frozen")
    bootstrap = rules.get("bootstrap", {})
    if bootstrap.get("primaryCluster") != "dependencyGroupID":
        raise ValueError("primary bootstrap cluster must be dependencyGroupID")
    if bootstrap.get("sensitivityCluster") != "workFamilyID":
        raise ValueError("bootstrap sensitivity cluster must be workFamilyID")
    if not is_positive_int(bootstrap.get("replicates")):
        raise ValueError("bootstrap replicate count must be a positive frozen integer")
    margins = rules.get("nonInferiorityMargins", {})
    for name, value in margins.items():
        if not is_number(value) or value < 0:
            raise ValueError(f"non-inferiority margin {name} is not frozen")
    for field in (
        "plannedStratification",
        "missingDataPolicy",
        "stoppingEnrollmentRule",
        "retryPolicy",
    ):
        value = rules.get(field)
        if value in (None, "", [], {}):
            raise ValueError(f"analysis rules are missing frozen {field}")
    retry = rules.get("retryPolicy", {})
    retry_count = retry.get("maximumInfrastructureRetriesPerScheduledRun")
    if not isinstance(retry_count, int) or isinstance(retry_count, bool) or retry_count < 0:
        raise ValueError("retry policy must freeze a non-negative infrastructure retry count")
    retry_classes = retry.get("allowedInfrastructureFailureClasses")
    if not isinstance(retry_classes, list) or not retry_classes \
            or any(not isinstance(value, str) or not value.strip() for value in retry_classes):
        raise ValueError("retry policy must freeze explicit infrastructure failure classes")
    stopping = rules.get("stoppingEnrollmentRule", {})
    target = stopping.get("automaticSplitAdequacyTarget") if isinstance(stopping, dict) else None
    if not is_positive_int(target):
        raise ValueError("stopping/enrollment rule must freeze a positive automatic-split adequacy target")
    split_adequacy = rules.get("splitAdequacy", {})
    for field in (
        "minimumEvaluableEventsPerLanguage",
        "minimumEvaluableEventsPerDependencyGroup",
    ):
        value = split_adequacy.get(field)
        if not is_positive_int(value):
            raise ValueError(f"split adequacy {field} is not frozen")
    coverage = rules.get("coverageGuardrails", {})
    for family in (
        "minimumUsefulResolvedCoverageByLanguage",
        "maximumCorrectOutputYieldLossByLanguage",
        "maximumDirectEvidenceOnlyBurdenByLanguage",
    ):
        values = coverage.get(family)
        if not isinstance(values, dict):
            raise ValueError(f"coverage guardrail {family} is missing")
        for language in ("en", "de"):
            value = values.get(language)
            if not is_number(value) or not 0 <= value <= 1:
                raise ValueError(f"coverage guardrail {family}.{language} is not frozen")
    merge = rules.get("mergeSafetyGuardrails", {})
    for field in (
        "maximumPredictedMergeImpurity",
        "maximumCollisionAffectedOccurrenceRate",
    ):
        value = merge.get(field)
        if not is_number(value) or not 0 <= value <= 1:
            raise ValueError(f"merge safety guardrail {field} is not frozen")
    checks = rules.get("requiredConfirmatoryChecks")
    if not isinstance(checks, list) or not REQUIRED_CONFIRMATORY_CHECKS.issubset(checks):
        raise ValueError("analysis rules do not require the complete confirmatory evidence set")


def require_frozen_endpoint_registry(registry: dict) -> None:
    if registry.get("status") != "frozen":
        raise ValueError("endpoint registry is not frozen")
    endpoints = registry.get("endpoints")
    if not isinstance(endpoints, list) or not endpoints:
        raise ValueError("endpoint registry has no endpoints")
    endpoint_ids: set[str] = set()
    for endpoint in endpoints:
        endpoint_id = endpoint.get("endpointID")
        if not isinstance(endpoint_id, str) or not endpoint_id:
            raise ValueError("endpoint registry contains an endpoint without endpointID")
        if endpoint_id in endpoint_ids:
            raise ValueError(f"endpoint registry contains duplicate endpointID {endpoint_id}")
        endpoint_ids.add(endpoint_id)
        if endpoint.get("requiredForRelease") is True:
            threshold = endpoint.get("thresholdValue")
            if not is_number(threshold):
                raise ValueError(f"required endpoint {endpoint_id} has no frozen threshold")
    missing = REQUIRED_ENDPOINT_IDS - endpoint_ids
    if missing:
        raise ValueError(
            "endpoint registry is missing required endpoints: " + ", ".join(sorted(missing))
        )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--corpus-manifest", type=Path, required=True)
    parser.add_argument("--holdout-manifest", type=Path, required=True)
    parser.add_argument("--gold-manifest", type=Path, action="append", required=True)
    parser.add_argument("--analysis-rules", type=Path, required=True)
    parser.add_argument("--endpoint-registry", type=Path, required=True)
    parser.add_argument("--sampling-amendment", type=Path, required=True)
    parser.add_argument(
        "--analysis-code",
        type=Path,
        default=Path(__file__).resolve().with_name("analyze_representative_book_checkpoints.py"),
    )
    parser.add_argument(
        "--release-aggregator-code",
        type=Path,
        default=Path(__file__).resolve().with_name(
            "aggregate_representative_book_release_evidence.py"
        ),
    )
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    corpus = json.loads(args.corpus_manifest.read_text(encoding="utf-8"))
    holdout = json.loads(args.holdout_manifest.read_text(encoding="utf-8"))
    gold_entries = [
        (path, json.loads(path.read_text(encoding="utf-8")))
        for path in args.gold_manifest
    ]
    rules = json.loads(args.analysis_rules.read_text(encoding="utf-8"))
    endpoint_registry = json.loads(args.endpoint_registry.read_text(encoding="utf-8"))
    sampling_amendment = json.loads(args.sampling_amendment.read_text(encoding="utf-8"))
    require_frozen_rules(rules)
    require_frozen_endpoint_registry(endpoint_registry)
    if endpoint_registry.get("protocolVersion") != corpus.get("protocolVersion"):
        raise ValueError("endpoint registry targets a different protocol")
    if sampling_amendment.get("status") != "frozen":
        raise ValueError("sampling/protocol amendment is not frozen")
    if sampling_amendment.get("confirmatoryExecutionAuthorized") is not True:
        raise ValueError("sampling/protocol amendment does not authorize confirmatory execution")
    if sampling_amendment.get("protocolVersion") != corpus.get("protocolVersion"):
        raise ValueError("sampling/protocol amendment targets a different protocol")

    gold_by_panel: dict[str, tuple[Path, dict]] = {}
    for path, gold in gold_entries:
        panel = gold.get("panel")
        if panel in gold_by_panel:
            raise ValueError(f"duplicate confirmatory gold manifest for panel {panel!r}")
        if gold.get("status") != "frozen" or gold.get("dataRole") != "confirmatory":
            raise ValueError(f"{path}: confirmatory gold manifest must be frozen")
        if panel not in {"ordinaryOccurrence", "representative"}:
            raise ValueError(f"{path}: unsupported confirmatory gold panel {panel!r}")
        if gold.get("checkpoints") != corpus.get("checkpoints"):
            raise ValueError(f"{path}: gold manifest checkpoint provenance differs from corpus")
        if gold.get("annotationProtocolVersion") != "independent-double-annotation-v1":
            raise ValueError(f"{path}: confirmatory gold is missing the frozen double-annotation protocol")
        gold_by_panel[panel] = (path, gold)
    required_panels = {"ordinaryOccurrence", "representative"}
    if set(gold_by_panel) != required_panels:
        missing = ", ".join(sorted(required_panels - set(gold_by_panel)))
        raise ValueError(f"confirmatory freeze requires both scoring panels; missing: {missing}")

    if holdout.get("checkpoints") != corpus.get("checkpoints"):
        raise ValueError("holdout checkpoint provenance differs from corpus")
    expected_sampling_policies = {
        panel: corpus.get("samplingPolicies", {}).get(panel)
        for panel in sorted(required_panels)
    }
    if any(not isinstance(value, str) or not value for value in expected_sampling_policies.values()):
        raise ValueError("corpus manifest is missing one or more confirmatory sampling policies")
    if holdout.get("samplingPolicies") != expected_sampling_policies:
        raise ValueError("holdout sampling policies differ from the frozen corpus policies")
    amended_policies = {
        panel: sampling_amendment.get("panels", {}).get(panel, {}).get("policyVersion")
        for panel in required_panels
    }
    if amended_policies != expected_sampling_policies:
        raise ValueError("sampling/protocol amendment policies differ from the corpus policies")

    corpus_confirmatory = {
        row["documentID"]: row["sourceSHA256"]
        for row in corpus.get("documents", [])
        if row.get("dataRole") == "confirmatory"
    }
    holdout_documents = {
        row["documentID"]: row["sourceSHA256"] for row in holdout.get("documents", [])
    }
    if holdout_documents != corpus_confirmatory:
        raise ValueError("holdout document set differs from the frozen confirmatory corpus")
    for panel, (_, gold) in gold_by_panel.items():
        expected_policy = expected_sampling_policies[panel]
        gold_documents = {
            row["documentID"]: row["sourceSHA256"] for row in gold.get("documents", [])
        }
        if gold_documents != corpus_confirmatory:
            raise ValueError(f"frozen {panel} gold does not cover the complete confirmatory corpus")
        for row in gold.get("documents", []):
            if row.get("candidateSelectionPolicyVersion") != expected_policy:
                raise ValueError(
                    f"{panel} gold document {row.get('documentID')} does not use policy {expected_policy}"
                )
            if row.get("annotationSchemaVersion") != 3:
                raise ValueError(
                    f"{panel} gold document {row.get('documentID')} lacks schema-v3 annotation provenance"
                )
            if row.get("unreviewedOccurrenceCount") != 0:
                raise ValueError(
                    f"{panel} gold document {row.get('documentID')} still has unreviewed occurrences"
                )
            scoring_count = (
                row.get("approvedOccurrenceCount", 0)
                + row.get("rejectedOccurrenceCount", 0)
            )
            if row.get("doubleAnnotatedOccurrenceCount") != scoring_count:
                raise ValueError(
                    f"{panel} gold document {row.get('documentID')} is not independently double annotated"
                )

    frozen_documents = []
    for panel in sorted(gold_by_panel):
        _, gold = gold_by_panel[panel]
        frozen_documents.extend(
            {
                "panel": panel,
                "documentID": row["documentID"],
                "sourceSHA256": row["sourceSHA256"],
                "annotationSHA256": row["annotationSHA256"],
                "sampledTextSHA256": row["sampledTextSHA256"],
                "candidateSelectionPolicyVersion": row["candidateSelectionPolicyVersion"],
            }
            for row in sorted(gold["documents"], key=lambda value: value["documentID"])
        )
    representative_path, _ = gold_by_panel["representative"]
    output = {
        "schemaVersion": 2,
        "status": "frozen",
        "protocolVersion": corpus.get("protocolVersion"),
        "frozenAtUTC": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "checkpoints": corpus["checkpoints"],
        "documentIDs": sorted(corpus_confirmatory),
        "documents": frozen_documents,
        "goldPanels": sorted(gold_by_panel),
        "samplingPolicies": expected_sampling_policies,
        "goldManifestSHA256ByPanel": {
            panel: sha256_file(path)
            for panel, (path, _) in sorted(gold_by_panel.items())
        },
        "goldAnnotationProtocolVersionByPanel": {
            panel: gold["annotationProtocolVersion"]
            for panel, (_, gold) in sorted(gold_by_panel.items())
        },
        "goldPanel": "representative",
        "samplingPolicy": expected_sampling_policies["representative"],
        "corpusManifestSHA256": sha256_file(args.corpus_manifest),
        "holdoutManifestSHA256": sha256_file(args.holdout_manifest),
        "goldManifestSHA256": sha256_file(representative_path),
        "analysisRulesSHA256": sha256_file(args.analysis_rules),
        "endpointRegistrySHA256": sha256_file(args.endpoint_registry),
        "samplingAmendmentSHA256": sha256_file(args.sampling_amendment),
        "analysisCodeSHA256": sha256_file(args.analysis_code),
        "releaseAggregatorCodeSHA256": sha256_file(args.release_aggregator_code),
        "checkpointExportHarnessSHA256": {
            checkpoint: harness_sha256(Path(__file__).resolve().parents[1], checkpoint)
            for checkpoint in ("A", "B", "C")
        },
        "bootstrapReplicates": rules["bootstrap"]["replicates"],
        "bootstrapPrimaryCluster": rules["bootstrap"]["primaryCluster"],
        "bootstrapSensitivityCluster": rules["bootstrap"]["sensitivityCluster"],
        "plannedStratification": rules["plannedStratification"],
        "splitAdequacy": rules["splitAdequacy"],
        "coverageGuardrails": rules["coverageGuardrails"],
        "mergeSafetyGuardrails": rules["mergeSafetyGuardrails"],
        "nonInferiorityMargins": rules["nonInferiorityMargins"],
        "missingDataPolicy": rules["missingDataPolicy"],
        "stoppingEnrollmentRule": rules["stoppingEnrollmentRule"],
        "retryPolicy": rules["retryPolicy"],
        "requiredConfirmatoryChecks": rules.get("requiredConfirmatoryChecks", []),
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(output, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"wrote frozen confirmatory experiment record: {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
