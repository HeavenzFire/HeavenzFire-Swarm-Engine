import { createHash } from "node:crypto";

const sha256 = (value) => createHash("sha256").update(value).digest("hex");

function canonicalize(value) {
  if (value === null || typeof value === "string" || typeof value === "boolean") return JSON.stringify(value);
  if (typeof value === "number") {
    if (!Number.isFinite(value)) throw new TypeError("Receipt numbers must be finite");
    return JSON.stringify(Object.is(value, -0) ? 0 : value);
  }
  if (Array.isArray(value)) return "[" + value.map((item) => canonicalize(item)).join(",") + "]";
  if (typeof value === "object") {
    const keys = Object.keys(value).sort();
    return "{" + keys.map((key) => {
      if (value[key] === undefined) throw new TypeError(`Undefined receipt property: ${key}`);
      return JSON.stringify(key) + ":" + canonicalize(value[key]);
    }).join(",") + "}";
  }
  throw new TypeError(`Unsupported receipt value: ${typeof value}`);
}

export function canonicalJson(value) {
  return canonicalize(value);
}

export function hashBytes(value) {
  return sha256(value);
}

export function hashJson(value) {
  return sha256(canonicalJson(value));
}

export function createReceipt(payload, previousReceiptHash = null) {
  if (!payload || typeof payload !== "object" || Array.isArray(payload)) {
    throw new TypeError("Receipt payload must be an object");
  }
  if ("receipt_hash" in payload || "previous_receipt_hash" in payload) {
    throw new TypeError("Pass an unhashed payload; chain fields are managed by createReceipt");
  }
  if (previousReceiptHash !== null && !/^[a-f0-9]{64}$/i.test(previousReceiptHash)) {
    throw new TypeError("previousReceiptHash must be a SHA-256 hex digest or null");
  }
  const receipt = { ...payload, previous_receipt_hash: previousReceiptHash };
  receipt.receipt_hash = hashJson(receipt);
  return receipt;
}

export function verifyReceipt(receipt, expectedPreviousHash = null) {
  const errors = [];
  if (!receipt || typeof receipt !== "object" || Array.isArray(receipt)) {
    return { valid: false, errors: ["receipt must be an object"] };
  }
  if (receipt.previous_receipt_hash !== expectedPreviousHash) errors.push("previous_receipt_hash mismatch");
  if (!/^[a-f0-9]{64}$/i.test(receipt.receipt_hash ?? "")) errors.push("receipt_hash is not a SHA-256 digest");
  else {
    const { receipt_hash, ...payload } = receipt;
    if (hashJson(payload) !== receipt_hash) errors.push("receipt_hash mismatch");
  }
  return { valid: errors.length === 0, errors };
}

export function verifyReceiptChain(receipts) {
  if (!Array.isArray(receipts)) throw new TypeError("receipts must be an array");
  let previous = null;
  const ids = new Set();
  const results = [];
  for (let index = 0; index < receipts.length; index += 1) {
    const receipt = receipts[index];
    const result = verifyReceipt(receipt, previous);
    if (receipt?.experiment_id) {
      if (ids.has(receipt.experiment_id)) result.errors.push("duplicate experiment_id");
      ids.add(receipt.experiment_id);
    }
    if (result.errors.length) result.valid = false;
    results.push({ index, experiment_id: receipt?.experiment_id ?? null, ...result });
    if (result.valid) previous = receipt.receipt_hash;
    else previous = null;
  }
  return { valid: results.every((item) => item.valid), count: receipts.length, results };
}
