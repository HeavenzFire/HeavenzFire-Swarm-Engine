import { useEffect, useState } from 'react';
import { CheckCircle2, Copy, Download, ShieldCheck, X, XCircle } from 'lucide-react';
import { verifyReceiptIntegrity } from '../engine/swarmCore';
import type {
  MerkleInclusionProof,
  ReceiptVerificationResult,
  TaskReceipt,
  TypedTaskArtifact,
} from '../types/swarm';

interface ReceiptInspectorModalProps {
  receipt: TaskReceipt | null;
  onClose: () => void;
}

export function ReceiptInspectorModal({ receipt, onClose }: ReceiptInspectorModalProps) {
  const [serverResult, setServerResult] = useState<ReceiptVerificationResult | null>(null);
  const [artifact, setArtifact] = useState<TypedTaskArtifact | null>(null);
  const [proof, setProof] = useState<MerkleInclusionProof | null>(null);
  const [verifying, setVerifying] = useState(false);
  const [copiedProof, setCopiedProof] = useState(false);

  useEffect(() => {
    setServerResult(null);
    setArtifact(null);
    setProof(null);
    setCopiedProof(false);
    if (!receipt) return;

    let cancelled = false;
    fetch(
      `/api/runs/${encodeURIComponent(receipt.runId)}/artifacts/${encodeURIComponent(receipt.taskId)}`
    )
      .then((r) => (r.ok ? r.json() : null))
      .then((d: { artifact?: TypedTaskArtifact } | null) => {
        if (!cancelled && d?.artifact) setArtifact(d.artifact);
      })
      .catch(() => {});

    fetch(
      `/api/runs/${encodeURIComponent(receipt.runId)}/merkle?taskId=${encodeURIComponent(receipt.taskId)}`
    )
      .then((r) => (r.ok ? r.json() : null))
      .then((d: { proof?: MerkleInclusionProof | null } | null) => {
        if (!cancelled && d?.proof) setProof(d.proof);
      })
      .catch(() => {});

    return () => {
      cancelled = true;
    };
  }, [receipt?.runId, receipt?.taskId, receipt?.receiptHash]);

  useEffect(() => {
    if (!receipt) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [receipt, onClose]);

  if (!receipt) return null;

  const clientVerification = verifyReceiptIntegrity(receipt);
  const validatorResult = artifact?.validatorResult ?? receipt.validatorResult ?? null;
  const effectiveType = artifact?.taskType ?? receipt.taskType ?? 'legacy_verdict';
  const effectiveBytes = artifact?.artifactBytes ?? receipt.artifactBytes ?? 0;

  const handleServerVerify = async () => {
    setVerifying(true);
    try {
      const resp = await fetch(
        `/api/runs/${encodeURIComponent(receipt.runId)}/tasks/${encodeURIComponent(receipt.taskId)}/verify`,
        { method: 'POST' }
      );
      if (resp.ok) {
        const json = (await resp.json()) as { verification: ReceiptVerificationResult };
        setServerResult(json.verification);
      }
    } finally {
      setVerifying(false);
    }
  };

  const handleCopyProof = () => {
    if (!proof) return;
    void navigator.clipboard.writeText(JSON.stringify(proof, null, 2));
    setCopiedProof(true);
    setTimeout(() => setCopiedProof(false), 1800);
  };

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="receipt-modal-title"
      className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/50"
      onClick={onClose}
    >
      <div
        className="w-full max-w-3xl bg-white border border-slate-200 rounded-xl shadow-xl overflow-hidden max-h-[90vh] flex flex-col"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="px-6 py-4 border-b border-slate-200 flex items-center justify-between gap-4">
          <div className="min-w-0">
            <h2 id="receipt-modal-title" className="font-display text-base font-semibold text-slate-900 truncate">
              {artifact?.title ?? `Receipt · ${receipt.taskId}`}
            </h2>
            <p className="text-xs text-slate-500 mt-0.5 font-mono truncate">
              {receipt.taskId} · {receipt.batchId ?? 'batch-0001'} · {effectiveType}
              {effectiveBytes > 0 ? ` · ${effectiveBytes} B` : ''} · {receipt.model} · {receipt.latencyMs} ms · {receipt.attempts} attempt(s)
              {receipt.reasonCode ? ` · ${receipt.reasonCode}` : ''}
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close receipt inspector"
            className="p-2 text-slate-400 hover:text-slate-900 rounded-lg shrink-0"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="p-6 space-y-4 overflow-y-auto text-xs">
          <div className="p-3.5 rounded-lg border border-slate-200 bg-slate-50 flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2 font-medium">
              {clientVerification.valid ? (
                <span className="inline-flex items-center gap-1.5 text-emerald-700">
                  <CheckCircle2 className="w-4 h-4" />
                  Client SHA-256 Verified
                  {receipt.artifactHash ? ' (taskType + input + artifact + validator + model)' : ' (legacy receipt)'}
                </span>
              ) : (
                <span className="inline-flex items-center gap-1.5 text-red-700">
                  <XCircle className="w-4 h-4" />
                  Hash Mismatch Detected
                </span>
              )}
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <a
                href={`/api/runs/${encodeURIComponent(receipt.runId)}/artifacts/${encodeURIComponent(receipt.taskId)}?download=1&format=md`}
                download={`${receipt.runId}-${receipt.taskId}.md`}
                className="inline-flex items-center gap-1.5 px-2.5 py-1.5 text-xs font-medium text-slate-700 bg-white border border-slate-200 rounded-md hover:bg-slate-100 whitespace-nowrap"
              >
                <Download className="w-3.5 h-3.5" />
                <span>.md</span>
              </a>
              <a
                href={`/api/runs/${encodeURIComponent(receipt.runId)}/artifacts/${encodeURIComponent(receipt.taskId)}?download=1&format=json`}
                download={`${receipt.runId}-${receipt.taskId}.json`}
                className="inline-flex items-center gap-1.5 px-2.5 py-1.5 text-xs font-medium text-slate-700 bg-white border border-slate-200 rounded-md hover:bg-slate-100 whitespace-nowrap"
              >
                <Download className="w-3.5 h-3.5" />
                <span>.json</span>
              </a>
              <button
                type="button"
                onClick={() => void handleServerVerify()}
                disabled={verifying}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium text-white bg-blue-600 rounded-md hover:bg-blue-700 disabled:opacity-50 whitespace-nowrap"
              >
                <ShieldCheck className="w-3.5 h-3.5" />
                <span>{verifying ? 'Verifying…' : 'Verify via Server'}</span>
              </button>
            </div>
          </div>

          {serverResult && (
            <div
              className={`p-3 rounded-lg border font-mono text-[11px] ${
                serverResult.valid
                  ? 'border-emerald-200 bg-emerald-50 text-emerald-900'
                  : 'border-red-200 bg-red-50 text-red-900'
              }`}
            >
              Server verification: valid={String(serverResult.valid)} · promptHash={String(serverResult.promptMatch)} · outputHash={String(serverResult.outputMatch)} · artifactHash={String(serverResult.artifactMatch ?? true)} · canonicalReceipt={String(serverResult.receiptMatch)}
            </div>
          )}

          {validatorResult && (
            <div>
              <div className="flex items-center justify-between mb-1.5">
                <span className="font-medium text-slate-700">
                  Automated Validator Checks (v{validatorResult.validatorVersion})
                </span>
                <span
                  className={`font-mono font-semibold ${
                    validatorResult.passed ? 'text-emerald-700' : 'text-red-700'
                  }`}
                >
                  {validatorResult.passed ? 'PASS' : 'FAIL'} · {validatorResult.score}/100
                </span>
              </div>
              <div className="divide-y divide-slate-200 border border-slate-200 rounded-lg overflow-hidden">
                {validatorResult.checks.map((chk) => (
                  <div
                    key={chk.id}
                    className="px-3 py-2 bg-slate-50 flex items-start justify-between gap-3"
                  >
                    <div className="min-w-0">
                      <div className="font-medium text-slate-800">{chk.label}</div>
                      <div className="text-[11px] text-slate-500 font-mono">{chk.detail}</div>
                    </div>
                    <span
                      className={`font-mono text-[11px] font-semibold shrink-0 ${
                        chk.passed ? 'text-emerald-700' : 'text-red-700'
                      }`}
                    >
                      {chk.passed ? 'PASS' : 'FAIL'}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          )}

          <div>
            <div className="font-medium text-slate-700 mb-1">
              Persisted Artifact Output {effectiveBytes > 0 ? `(${effectiveBytes} bytes)` : ''}
            </div>
            <pre className="p-3.5 rounded-lg border border-slate-200 bg-slate-50 text-slate-900 font-mono text-[11px] leading-relaxed whitespace-pre-wrap overflow-x-auto max-h-96">
              {artifact?.outputText ||
                receipt.output ||
                (receipt.errorMessage
                  ? `Error (${receipt.reasonCode ?? 'ERROR'}): ${receipt.errorMessage}`
                  : 'No output')}
            </pre>
          </div>

          <details className="border border-slate-200 rounded-lg overflow-hidden">
            <summary className="px-3.5 py-2 bg-slate-50 font-medium text-slate-700 cursor-pointer select-none">
              Inspect Prompt Payload
            </summary>
            <pre className="p-3.5 bg-white font-mono text-[11px] text-slate-700 whitespace-pre-wrap overflow-x-auto border-t border-slate-200">
              {receipt.prompt}
            </pre>
          </details>

          {proof && (
            <div className="border border-slate-200 rounded-lg p-3.5 bg-slate-50 space-y-2">
              <div className="flex items-center justify-between gap-2">
                <span className="font-medium text-slate-800">
                  Merkle Inclusion Proof (leaf #{proof.leafIndex} of {proof.leafCount}, depth {proof.depth})
                </span>
                <button
                  type="button"
                  onClick={handleCopyProof}
                  className="inline-flex items-center gap-1 px-2 py-1 text-[11px] font-medium text-slate-700 bg-white border border-slate-200 rounded hover:bg-slate-100"
                >
                  <Copy className="w-3 h-3" />
                  <span>{copiedProof ? 'Copied' : 'Copy Proof JSON'}</span>
                </button>
              </div>
              <div className="font-mono text-[11px] text-slate-600 truncate">
                root: {proof.root}
              </div>
            </div>
          )}

          {receipt.attemptHistory && receipt.attemptHistory.length > 0 && (
            <div>
              <div className="font-medium text-slate-700 mb-1">
                Attempt History ({receipt.attemptHistory.length})
              </div>
              <div className="divide-y divide-slate-200 border border-slate-200 rounded-lg overflow-hidden">
                {receipt.attemptHistory.map((att) => (
                  <div
                    key={`${att.attempt}-${att.startedAt}`}
                    className="px-3 py-2 bg-slate-50 font-mono text-[11px] flex items-center justify-between gap-3"
                  >
                    <span className="text-slate-800">
                      #{att.attempt} · {att.nodeId} ({att.model})
                    </span>
                    <span className={att.outcome === 'ok' ? 'text-emerald-700' : 'text-red-700'}>
                      {att.outcome.toUpperCase()}
                      {att.reasonCode ? ` (${att.reasonCode})` : ''} · {att.latencyMs} ms
                    </span>
                  </div>
                ))}
              </div>
            </div>
          )}

          <dl className="space-y-1.5 font-mono text-[11px] pt-2 border-t border-slate-200">
            <div className="flex justify-between gap-4">
              <dt className="text-slate-500 shrink-0">taskType</dt>
              <dd className="text-slate-800 truncate">{effectiveType}</dd>
            </div>
            <div className="flex justify-between gap-4">
              <dt className="text-slate-500 shrink-0">batchId</dt>
              <dd className="text-slate-800 truncate">{receipt.batchId ?? 'batch-0001'}</dd>
            </div>
            <div className="flex justify-between gap-4">
              <dt className="text-slate-500 shrink-0">receiptHash</dt>
              <dd className="text-slate-800 truncate">{receipt.receiptHash}</dd>
            </div>
            {receipt.inputHash && (
              <div className="flex justify-between gap-4">
                <dt className="text-slate-500 shrink-0">inputHash</dt>
                <dd className="text-slate-800 truncate">{receipt.inputHash}</dd>
              </div>
            )}
            {receipt.artifactHash && (
              <div className="flex justify-between gap-4">
                <dt className="text-slate-500 shrink-0">artifactHash</dt>
                <dd className="text-slate-800 truncate">{receipt.artifactHash}</dd>
              </div>
            )}
            <div className="flex justify-between gap-4">
              <dt className="text-slate-500 shrink-0">promptHash</dt>
              <dd className="text-slate-800 truncate">{receipt.promptHash}</dd>
            </div>
            <div className="flex justify-between gap-4">
              <dt className="text-slate-500 shrink-0">outputHash</dt>
              <dd className="text-slate-800 truncate">{receipt.outputHash}</dd>
            </div>
            <div className="flex justify-between gap-4">
              <dt className="text-slate-500 shrink-0">interactionId</dt>
              <dd className="text-slate-800 truncate">{receipt.interactionId ?? '—'}</dd>
            </div>
            <div className="flex justify-between gap-4">
              <dt className="text-slate-500 shrink-0">completedAt</dt>
              <dd className="text-slate-800 truncate">{receipt.completedAt}</dd>
            </div>
          </dl>
        </div>
      </div>
    </div>
  );
}
