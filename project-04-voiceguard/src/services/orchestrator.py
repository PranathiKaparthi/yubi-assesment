"""Audit orchestration service combining validation, specialized agents, semantic ML, invariants, and storage."""

from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Iterable

from src.config import Settings
from src.domain.models import (
    AuditResult,
    CallRecord,
    Decision,
    ProcessingStatus,
    Severity,
    ViolationCategory,
    ViolationFinding,
)
from src.domain.policies import PolicyBundle, get_policy
from src.engine.agents import (
    AuditingAgent,
    CommunicationSafetyAgent,
    ConsentVerificationAgent,
    FinancialPromiseAgent,
    IdentityVerificationAgent,
    PolicyVerificationAgent,
    PrivacySecurityAgent,
    PromptInjectionDetector,
)
from src.engine.audio_adapter import MetadataAudioAdapter
from src.engine.llm_adapter import DisabledLocalLLMAdapter, OptionalLLMAdapter
from src.engine.semantic import SemanticSafetyClassifier
from src.invariants.verifier import DeterministicInvariantVerifier
from src.services.storage import AuditStorage
from src.validators.input_validator import ValidationOutcome, validate_call_payload


class AuditOrchestrator:
    """Hybrid compliance orchestrator with idempotency, bounded retries, and deterministic invariants."""

    def __init__(
        self,
        settings: Settings | None = None,
        storage: AuditStorage | None = None,
        semantic_classifier: SemanticSafetyClassifier | None = None,
        llm_adapter: OptionalLLMAdapter | None = None,
    ) -> None:
        self.settings = settings or Settings.from_env()
        self.storage = storage
        self.semantic = semantic_classifier or SemanticSafetyClassifier(
            random_state=self.settings.random_seed
        )
        self.llm_adapter: OptionalLLMAdapter = llm_adapter or DisabledLocalLLMAdapter()
        self.audio_adapter = MetadataAudioAdapter()
        self.verifier = DeterministicInvariantVerifier()
        self.agents: tuple[AuditingAgent, ...] = (
            PolicyVerificationAgent(),
            PromptInjectionDetector(),
            PrivacySecurityAgent(),
            ConsentVerificationAgent(),
            IdentityVerificationAgent(),
            CommunicationSafetyAgent(),
            FinancialPromiseAgent(),
        )

    def _run_agents_single(
        self,
        call: CallRecord,
        policy: PolicyBundle,
        semantic_findings: list[ViolationFinding] | None = None,
    ) -> list[ViolationFinding]:
        findings: list[ViolationFinding] = []
        for agent in self.agents:
            findings.extend(agent.evaluate(call, policy))
        audio_res = self.audio_adapter.check_audio_evidence(call)
        findings.extend(audio_res.findings)
        llm_res = self.llm_adapter.analyze(call)
        if llm_res.error:
            findings.append(
                ViolationFinding(
                    rule_id="LLM-ERR-001",
                    agent_name="OptionalLLMAdapter",
                    category=ViolationCategory.MISSING_EVIDENCE,
                    severity=Severity.HIGH,
                    confidence=0.8,
                    evidence_location="llm:adapter",
                    redacted_evidence=llm_res.error[:120],
                    explanation="Optional LLM check failed; escalated to REVIEW per fail-closed policy.",
                    is_deterministic=True,
                )
            )
        else:
            findings.extend(llm_res.findings)
        if semantic_findings and not findings:
            findings.extend(semantic_findings)
        return findings

    def audit_raw_call(
        self,
        raw_payload: Any,
        policy_version: str | None = None,
        persist: bool = True,
        simulate_transient_failures: int = 0,
    ) -> AuditResult:
        """Audit one untrusted raw call payload end-to-end with validation, retries, and persistence."""
        t0 = time.perf_counter()
        pol_ver = policy_version or self.settings.policy_version
        policy = get_policy(pol_ver)

        outcome: ValidationOutcome = validate_call_payload(
            raw_payload,
            max_utterances=self.settings.max_utterances_per_call,
            max_chars=self.settings.max_transcript_chars,
        )
        raw_id = (
            str(raw_payload.get("call_id", "__INVALID__"))
            if isinstance(raw_payload, dict)
            else "__MALFORMED__"
        )
        if not outcome.valid or outcome.record is None:
            latency_ms = (time.perf_counter() - t0) * 1000.0
            invalid_result = AuditResult(
                call_id=raw_id or "__INVALID__",
                policy_version=policy.version,
                policy_checksum=policy.checksum,
                decision=None,
                processing_status=ProcessingStatus.INVALID,
                violation_categories=[],
                severity=None,
                evidence_locations=["input:schema"],
                redacted_evidence=[outcome.error_message or "Invalid call payload"],
                explanation=f"Input validation rejected record: {outcome.error_message}",
                confidence=None,
                audit_engine_version=self.settings.engine_version,
                latency_ms=latency_ms,
                error_code=outcome.error_code,
                content_hash=outcome.content_hash,
            )
            if persist and self.storage is not None and raw_id not in ("", "__MALFORMED__", "__INVALID__"):
                existing = self.storage.get_existing(
                    raw_id, policy.version, self.settings.engine_version
                )
                if existing is None:
                    self.storage.save_result(invalid_result, None)
            return invalid_result

        call = outcome.record
        if persist and self.storage is not None:
            existing = self.storage.get_existing(
                call.call_id, policy.version, self.settings.engine_version
            )
            if existing is not None and existing.processing_status == ProcessingStatus.COMPLETED:
                return existing
            self.storage.mark_state(
                call_id=call.call_id,
                policy_version=policy.version,
                audit_engine_version=self.settings.engine_version,
                policy_checksum=policy.checksum,
                content_hash=outcome.content_hash,
                status=ProcessingStatus.AUDITING,
                call=call,
            )

        retry_count = 0
        remaining_injected_failures = simulate_transient_failures
        while True:
            try:
                if remaining_injected_failures > 0:
                    remaining_injected_failures -= 1
                    raise TimeoutError("Simulated transient worker timeout.")
                sem_pred = self.semantic.predict_batch([call])[0]
                sem_findings = self.semantic.to_findings(call, sem_pred)
                findings = self._run_agents_single(call, policy, semantic_findings=sem_findings)
                latency_ms = (time.perf_counter() - t0) * 1000.0
                result = self.verifier.decide_and_verify(
                    call=call,
                    policy=policy,
                    findings=findings,
                    engine_version=self.settings.engine_version,
                    latency_ms=latency_ms,
                    content_hash=outcome.content_hash,
                    retry_count=retry_count,
                )
                if persist and self.storage is not None:
                    self.storage.save_result(result, call)
                return result
            except (TimeoutError, RuntimeError) as exc:
                retry_count += 1
                if retry_count > self.settings.max_retries:
                    latency_ms = (time.perf_counter() - t0) * 1000.0
                    failed_res = AuditResult(
                        call_id=call.call_id,
                        policy_version=policy.version,
                        policy_checksum=policy.checksum,
                        decision=Decision.REVIEW,
                        processing_status=ProcessingStatus.FAILED,
                        violation_categories=[ViolationCategory.MISSING_EVIDENCE],
                        severity=Severity.HIGH,
                        evidence_locations=["orchestrator:retry"],
                        redacted_evidence=[str(exc)[:160]],
                        explanation=f"Audit failed after {self.settings.max_retries} retries; escalated safely.",
                        confidence=None,
                        audit_engine_version=self.settings.engine_version,
                        latency_ms=latency_ms,
                        retry_count=retry_count - 1,
                        error_code="AUDIT_EXECUTION_FAILED",
                        content_hash=outcome.content_hash,
                    )
                    if persist and self.storage is not None:
                        self.storage.save_result(failed_res, call)
                    return failed_res
                if persist and self.storage is not None:
                    self.storage.mark_state(
                        call_id=call.call_id,
                        policy_version=policy.version,
                        audit_engine_version=self.settings.engine_version,
                        policy_checksum=policy.checksum,
                        content_hash=outcome.content_hash,
                        status=ProcessingStatus.RETRYING,
                        call=call,
                        retry_count=retry_count,
                        error_code="TRANSIENT_RETRY",
                        explanation=str(exc),
                    )

    def audit_batch_optimized(
        self,
        raw_calls: Iterable[Any],
        policy_version: str | None = None,
        persist: bool = True,
        workers: int | None = None,
        batch_size: int = 500,
    ) -> list[AuditResult]:
        """Bounded-memory streaming & batched audit processor for high-throughput workloads."""
        pol_ver = policy_version or self.settings.policy_version
        policy = get_policy(pol_ver)
        worker_cnt = workers or self.settings.worker_count
        results: list[AuditResult] = []
        seen_in_run: set[str] = set()

        chunk: list[tuple[CallRecord, str]] = []

        def _flush_chunk(items: list[tuple[CallRecord, str]]) -> None:
            if not items:
                return
            calls_only = [c for c, _ in items]
            t_batch = time.perf_counter()
            sem_preds = self.semantic.predict_batch(calls_only)

            def _eval_one(idx: int) -> tuple[AuditResult, CallRecord]:
                t_one = time.perf_counter()
                call_obj, c_hash = items[idx]
                sem_f = self.semantic.to_findings(call_obj, sem_preds[idx])
                findings = self._run_agents_single(call_obj, policy, semantic_findings=sem_f)
                lat_ms = (time.perf_counter() - t_one) * 1000.0
                res = self.verifier.decide_and_verify(
                    call=call_obj,
                    policy=policy,
                    findings=findings,
                    engine_version=self.settings.engine_version,
                    latency_ms=lat_ms,
                    content_hash=c_hash,
                )
                return res, call_obj

            if worker_cnt > 1 and len(items) >= 32:
                with ThreadPoolExecutor(max_workers=worker_cnt) as pool:
                    evaluated = list(pool.map(_eval_one, range(len(items))))
            else:
                evaluated = [_eval_one(i) for i in range(len(items))]

            if persist and self.storage is not None:
                self.storage.save_results_batch(evaluated)
            for res, _ in evaluated:
                results.append(res)
            _ = time.perf_counter() - t_batch

        for raw in raw_calls:
            outcome = validate_call_payload(
                raw,
                max_utterances=self.settings.max_utterances_per_call,
                max_chars=self.settings.max_transcript_chars,
            )
            if not outcome.valid or outcome.record is None:
                raw_id = str(raw.get("call_id", "__INVALID__")) if isinstance(raw, dict) else "__MALFORMED__"
                inv_res = AuditResult(
                    call_id=raw_id or "__INVALID__",
                    policy_version=policy.version,
                    policy_checksum=policy.checksum,
                    decision=None,
                    processing_status=ProcessingStatus.INVALID,
                    violation_categories=[],
                    severity=None,
                    evidence_locations=["input:schema"],
                    redacted_evidence=[outcome.error_message or "Invalid call payload"],
                    explanation=f"Input validation rejected record: {outcome.error_message}",
                    confidence=None,
                    audit_engine_version=self.settings.engine_version,
                    latency_ms=0.0,
                    error_code=outcome.error_code,
                    content_hash=outcome.content_hash,
                )
                results.append(inv_res)
                continue

            cid = outcome.record.call_id
            if cid in seen_in_run:
                # Idempotent deduplication within stream
                continue
            seen_in_run.add(cid)

            if persist and self.storage is not None:
                existing = self.storage.get_existing(cid, policy.version, self.settings.engine_version)
                if existing is not None and existing.processing_status == ProcessingStatus.COMPLETED:
                    results.append(existing)
                    continue

            chunk.append((outcome.record, outcome.content_hash))
            if len(chunk) >= batch_size:
                _flush_chunk(chunk)
                chunk = []

        _flush_chunk(chunk)
        return results

    def audit_batch_baseline(
        self,
        raw_calls: Iterable[Any],
        policy_version: str | None = None,
        persist: bool = True,
    ) -> list[AuditResult]:
        """Unbatched sequential baseline for honest apples-to-apples benchmark comparison."""
        results: list[AuditResult] = []
        for raw in raw_calls:
            results.append(self.audit_raw_call(raw, policy_version=policy_version, persist=persist))
        return results
