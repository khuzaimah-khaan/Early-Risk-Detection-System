"""Check every extracted indicator against the text that was actually parsed from the document.

Same rules as the prototype validators (Backend/llm_prototype/*_validator.py): the reference must
exist and the excerpt must be present at that reference.  Page and section are taken from the parsed
chunk, never from the model, so a location cannot be invented.  Nothing is silently corrected.
"""
import re
import unicodedata

MIN_EXCERPT_CHARS = 12


def normalize_text(text: str) -> str:
    text = unicodedata.normalize("NFKC", text or "")
    text = text.translate(str.maketrans({"‘": "'", "’": "'", "“": '"', "”": '"', "­": None}))
    return re.sub(r"\s+", " ", text).strip().casefold()


def _number_in(value: float, excerpt: str) -> bool:
    found = [float(n.replace(",", "")) for n in re.findall(r"(?<![\w.])\d[\d,]*(?:\.\d+)?", excerpt)]
    return any(abs(n - value) < 1e-9 for n in found)


def validate_indicator(item: dict, document_id: str, chunks: list[dict], numeric_types: tuple = ()) -> dict:
    """Return the indicator with ``evidence_status`` (VALIDATED | REJECTED), location and reason."""
    out = dict(item)
    by_id = {c["chunk_id"]: c for c in chunks}
    chunk = by_id.get(str(item.get("chunk_id")))
    excerpt = normalize_text(item.get("evidence_excerpt") or "")
    reason = None
    if str(item.get("document_id")) != str(document_id):
        reason = "UNKNOWN_DOCUMENT: the indicator refers to a document that was not analysed."
    elif chunk is None:
        reason = f"UNKNOWN_LOCATION: '{item.get('chunk_id')}' does not exist in the document."
    elif len(excerpt) < MIN_EXCERPT_CHARS:
        reason = "EXCERPT_TOO_SHORT: not enough text to verify."
    elif excerpt not in normalize_text(chunk["text"]):
        elsewhere = next((c["location"] for c in chunks if excerpt in normalize_text(c["text"])), None)
        reason = (f"WRONG_LOCATION: the excerpt is at {elsewhere}, not {chunk['location']}." if elsewhere
                  else "EXCERPT_NOT_FOUND: the quoted text is not in the document.")
    elif item.get("type") in numeric_types and (item.get("value") is None or not _number_in(float(item["value"]), excerpt)):
        reason = "VALUE_NOT_IN_EXCERPT: the reported number does not appear in the quoted text."

    out["evidence_status"] = "REJECTED" if reason else "VALIDATED"
    out["rejection_reason"] = reason
    out["page"] = chunk["page"] if chunk and not reason else None
    out["section"] = chunk["section"] if chunk and not reason else None
    out["source_location"] = chunk["location"] if chunk and not reason else None
    if reason:
        out["requires_review"] = True
    return out
