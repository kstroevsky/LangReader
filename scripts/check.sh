#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
RUN_BUILD=1

if [[ $# -gt 1 || "${1:-}" == "-h" || "${1:-}" == "--help" ]]; then
  echo "Usage: $0 [--no-build]" >&2
  exit 1
fi

if [[ "${1:-}" == "--no-build" ]]; then
  RUN_BUILD=0
elif [[ $# -eq 1 ]]; then
  echo "Unknown option: $1" >&2
  echo "Usage: $0 [--no-build]" >&2
  exit 1
fi

cd "$ROOT_DIR"
export CLANG_MODULE_CACHE_PATH="${CLANG_MODULE_CACHE_PATH:-/private/tmp/leafreader-clang-cache}"

echo "==> Checking whitespace"
git diff --check

echo "==> Testing wiki Han-script scanner"
./scripts/test_check_wiki_han.sh

echo "==> Checking wiki"
./scripts/check_wiki.sh

echo "==> Testing accepted-artifact release publication"
python3 ./scripts/test_release_publication.py

echo "==> Checking UI theme coverage"
./scripts/check_ui_theme.sh

echo "==> Checking core portability"
./scripts/check_core_portable.sh

echo "==> Checking Core semantic ownership"
./scripts/check_core_semantics.sh

echo "==> Checking vocabulary language boundaries"
python3 ./scripts/check_vocabulary_language_boundaries.py

echo "==> Checking one-way validation boundary"
python3 ./scripts/check_validation_boundary.py --self-test --final

echo "==> Checking Reader native-view access seam"
bash ./scripts/check_reader_native_access.sh

echo "==> Building with strict Swift 6 warnings"
swift build -Xswiftc -warnings-as-errors

echo "==> Running strict Swift 6 tests"
swift test -Xswiftc -warnings-as-errors

echo "==> Running regression harness"
./scripts/run_tests.sh

echo "==> Testing performance-capture validator"
bash ./scripts/test_perf_capture_validator.sh

echo "==> Testing vocabulary assessment evaluator"
bash ./scripts/test_vocabulary_assessment_evaluator.sh

echo "==> Testing vocabulary observation model and calibration fitter"
bash ./scripts/check_vocabulary_observation_model.sh

echo "==> Testing vocabulary validation-study dataset"
python3 ./scripts/validate_vocabulary_validation_study.py --self-test
python3 ./scripts/run_vocabulary_validation_study_rehearsal.py --self-test
python3 ./scripts/check_vocabulary_sap_template.py --self-test
./scripts/test_vocabulary_pos_fixtures.sh
bash ./scripts/test_vocabulary_lexical_partitions.sh
bash ./scripts/test_vocabulary_representative_book_candidates.sh
bash ./scripts/test_vocabulary_representative_book_materializer.sh
bash ./scripts/test_vocabulary_representative_book_sample_bundle.sh
python3 ./scripts/analyze_representative_book_checkpoints.py --self-test
python3 ./scripts/build_representative_book_assessment_evidence.py --self-test
python3 ./scripts/build_representative_book_performance_evidence.py --self-test
python3 ./scripts/build_representative_book_development_pilot_evidence.py --self-test
python3 ./scripts/build_representative_book_development_pilot_evidence.py --check-contract --pilot-contract ./docs/plans/vocabulary-validation-evidence/representative-book-development-pilot-v1.json
python3 ./scripts/run_representative_book_checkpoint_exports.py --self-test
python3 ./scripts/test_representative_book_checkpoint_language_routing.py
python3 ./scripts/test_representative_book_natural_language_routing.py
python3 ./scripts/test_representative_book_source_bound_language_parity.py
python3 ./scripts/test_representative_book_multi_unit_language_parity.py
python3 ./scripts/run_swift_xctest_filter.py --self-test
python3 ./scripts/run_representative_book_invariant_suite.py --self-test
python3 ./scripts/validate_representative_book_scenario_registry.py
python3 ./scripts/test_representative_book_experiment_contracts.py
python3 ./scripts/test_representative_book_probability_audit.py
python3 ./scripts/test_representative_book_development_audit_inventory.py
python3 ./scripts/test_representative_book_development_audit_preflight.py
python3 ./scripts/test_representative_book_development_calibration_preparation.py
python3 ./scripts/test_representative_book_development_calibration_authorization.py
python3 ./scripts/test_representative_book_development_actor_sessions.py
python3 ./scripts/test_representative_book_development_calibration_journey.py
python3 ./scripts/test_representative_book_development_calibration_freeze.py
python3 ./scripts/test_representative_book_development_probability_admission.py
python3 ./scripts/test_representative_book_release_evidence.py

echo "==> Testing vocabulary cross-format fixtures"
python3 ./scripts/generate_vocabulary_preparation_fixtures.py --check

echo "==> Checking vocabulary evidence status register"
python3 ./scripts/build_vocabulary_evidence_register.py --check

echo "==> Testing approved disabled calibration assignment design"
python3 ./scripts/validate_vocabulary_calibration_assignment_package.py --self-test

echo "==> Checking sealed vocabulary development-confirmation reservation"
python3 ./scripts/validate_vocabulary_development_confirmation_reservation.py --self-test

echo "==> Checking sealed post-extraction development-confirmation reservation"
python3 ./scripts/validate_vocabulary_development_confirmation_reservation_v2.py --self-test

echo "==> Checking sealed historical post-cleanup development-confirmation reservation"
python3 ./scripts/validate_vocabulary_development_confirmation_reservation_v3.py --self-test

echo "==> Checking sealed historical German-portability development-confirmation reservation"
python3 ./scripts/validate_vocabulary_development_confirmation_reservation_v4.py --self-test

echo "==> Checking sealed historical graceful-degradation development-confirmation reservation"
python3 ./scripts/validate_vocabulary_development_confirmation_reservation_v5.py --self-test

echo "==> Checking sealed historical OtherWord-POS development-confirmation reservation"
python3 ./scripts/validate_vocabulary_development_confirmation_reservation_v6.py --self-test

echo "==> Checking sealed historical lexical-reconciliation development-confirmation reservation"
python3 ./scripts/validate_vocabulary_development_confirmation_reservation_v7.py --self-test

echo "==> Checking sealed historical lexical-uncertainty development-confirmation reservation"
python3 ./scripts/validate_vocabulary_development_confirmation_reservation_v8.py --self-test

echo "==> Checking sealed historical conservative-reconciliation development-confirmation reservation"
python3 ./scripts/validate_vocabulary_development_confirmation_reservation_v9.py --self-test

echo "==> Checking sealed historical protocol-identity development-confirmation reservation"
python3 ./scripts/validate_vocabulary_development_confirmation_reservation_v10.py --self-test

echo "==> Checking sealed historical conflict-ambiguity development-confirmation reservation"
python3 ./scripts/validate_vocabulary_development_confirmation_reservation_v11.py --self-test

echo "==> Checking sealed historical cross-format candidate-identity development-confirmation reservation"
python3 ./scripts/validate_vocabulary_development_confirmation_reservation_v12.py --self-test

echo "==> Checking sealed historical validation-alignment development-confirmation reservation"
python3 ./scripts/validate_vocabulary_development_confirmation_reservation_v13.py --self-test

echo "==> Checking sealed historical reconciliation-observability development-confirmation reservation"
python3 ./scripts/validate_vocabulary_development_confirmation_reservation_v14.py --self-test

echo "==> Checking sealed historical immutable-observation development-confirmation reservation"
python3 ./scripts/validate_vocabulary_development_confirmation_reservation_v15.py --self-test

echo "==> Checking sealed historical language-frequency-provenance development-confirmation reservation"
python3 ./scripts/validate_vocabulary_development_confirmation_reservation_v16.py --self-test

echo "==> Checking sealed historical language-identity-capability development-confirmation reservation"
python3 ./scripts/validate_vocabulary_development_confirmation_reservation_v17.py --self-test

echo "==> Checking sealed validation-language-identity development-confirmation reservation"
python3 ./scripts/validate_vocabulary_development_confirmation_reservation_v18.py --self-test

echo "==> Checking sealed current lexical-reconciliation development-confirmation reservation"
python3 ./scripts/validate_vocabulary_development_confirmation_reservation_v19.py --self-test

echo "==> Checking frozen vocabulary warm-compatibility development reservation"
python3 ./scripts/validate_vocabulary_longitudinal_compatibility_manifest.py \
  ./docs/plans/vocabulary-validation-evidence/longitudinal-compatibility-development-manifest-v1.json \
  --self-test
python3 ./scripts/build_vocabulary_longitudinal_compatibility_run_manifest.py --check

echo "==> Checking frozen warm question-path forensic reservation"
python3 ./scripts/validate_warm_question_path_forensic_manifest.py \
  ./docs/plans/vocabulary-validation-evidence/warm-question-path-forensic-manifest-v1.json \
  --self-test
python3 ./scripts/build_warm_question_path_forensic_run_manifest.py --check

echo "==> Checking frozen warm question-path forensic repair"
python3 ./scripts/validate_warm_question_path_forensic_repair_manifest.py \
  ./docs/plans/vocabulary-validation-evidence/warm-question-path-forensic-repair-manifest-v2.json \
  --self-test

echo "==> Checking frozen high-consequence known-confirmation reservation"
python3 ./scripts/validate_high_consequence_known_confirmation_manifest.py \
  ./docs/plans/vocabulary-validation-evidence/high-consequence-known-confirmation-manifest-v1.json \
  --self-test
python3 ./scripts/build_high_consequence_known_confirmation_run_manifest.py --check

echo "==> Checking vocabulary tail-risk acceptance definitions"
python3 ./scripts/validate_vocabulary_tail_risk_contract.py --self-test

echo "==> Checking blocked pretest-interference development protocol"
python3 ./scripts/validate_pretest_interference_protocol.py --self-test
python3 ./scripts/build_pretest_interference_rehearsal.py --check --self-test

echo "==> Checking blocked repeat-response dependence protocol"
python3 ./scripts/validate_repeat_response_dependence_protocol.py --self-test
python3 ./scripts/build_repeat_response_dependence_rehearsal.py --check --self-test

echo "==> Checking vocabulary protocol alignment amendments"
python3 ./scripts/validate_protocol_alignment_amendments.py --self-test
python3 ./scripts/build_protocol_alignment_rehearsals.py --check --self-test

echo "==> Checking vocabulary independent-review decision packet"
python3 ./scripts/validate_independent_review_decision_packet.py --self-test
python3 ./scripts/build_independent_review_rehearsal.py --check --self-test

echo "==> Testing vocabulary domain resource builders"
bash ./scripts/test_vocabulary_domain_resource_builders.sh

echo "==> Testing vocabulary benchmark series summarizer"
python3 ./scripts/summarize_vocabulary_assessment_benchmarks.py --self-test

echo "==> Testing vocabulary stopping comparison"
python3 ./scripts/compare_vocabulary_stopping_reports.py --self-test

if [[ "$RUN_BUILD" -eq 1 ]]; then
  echo "==> Building docs site"
  DOCS_SITE_DIR="$(mktemp -d "${TMPDIR:-/tmp}/leafreader-docs-check.XXXXXX")"
  LEAFREADER_DOCS_SITE_DIR="$DOCS_SITE_DIR" ./scripts/build_docs_site.sh
  LEAFREADER_DOCS_SITE_DIR="$DOCS_SITE_DIR" ./scripts/check_docs_visual.sh

  echo "==> Building app"
  REQUIRE_BUNDLED_SPEECH_RUNTIMES=1 ./scripts/build_app.sh

  echo "==> Checking app bundle"
  ./Tests/LeafReaderTests/ReadAloud/PiperRuntimeBundleTests.sh "Leaf Vocabulary.app"

  # Opt-in: it drives the real app, so it needs a logged-in GUI session and
  # Accessibility permission, and it takes over the screen while it runs.
  if [[ "${LEAFVOCAB_UI_SMOKE:-0}" == "1" ]]; then
    echo "==> Running UI smoke test"
    set +e
    ./scripts/check_ui_smoke.sh
    ui_smoke_status=$?
    set -e
    # 3 is the only code that means "skipped"; the script proves the app is still
    # running before it uses it. 2 is an infrastructure failure — a missing build,
    # a failed launch, a crash — and used to be reported here as a skip, which let
    # the whole suite pass on an app that never started.
    if [[ "$ui_smoke_status" -eq 3 ]]; then
      echo "    skipped: the app's accessibility tree was unreadable (grant Accessibility permission)"
    elif [[ "$ui_smoke_status" -ne 0 ]]; then
      exit "$ui_smoke_status"
    fi
  else
    echo "==> Skipping UI smoke test (set LEAFVOCAB_UI_SMOKE=1 to run)"
  fi
else
  echo "==> Skipping app build"
fi

echo "All checks passed."
