import re
from typing import Optional, Sequence, Tuple

from app.core.exceptions import InvalidInquiryInputError
from app.models.inquiry import (
    Budget,
    ExtractedField,
    InquiryExtraction,
    Provenance,
)


EMAIL_PATTERN = re.compile(
    r"(?<![\w.!#$%&'*+/=?^`{|}~-])"
    r"[A-Za-z0-9.!#$%&'*+/=?^`{|}~-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+"
    r"(?![\w.-])"
)
INVALID_EMAIL_TOKEN_PATTERN = re.compile(r"[A-Za-z0-9.!#$%&'*+/=?^`{|}~-]+@[^\s,;]+")


def validate_inquiry_text(message: object) -> str:
    if not isinstance(message, str):
        raise InvalidInquiryInputError("Inquiry message must be a string.")
    if not message.strip():
        raise InvalidInquiryInputError("Inquiry message cannot be empty.")
    return message.strip()


def extract_email(message: str) -> Tuple[ExtractedField[str], Tuple[str, ...]]:
    candidates = [token.strip(".,;()[]{}<>\"'") for token in INVALID_EMAIL_TOKEN_PATTERN.findall(message)]
    valid = [candidate for candidate in candidates if EMAIL_PATTERN.fullmatch(candidate)]
    issues = tuple(f"Invalid email address: {candidate}" for candidate in candidates if candidate not in valid)
    if valid:
        return ExtractedField(valid[0], Provenance.EXPLICIT), issues
    return ExtractedField.unknown(), issues


def extract_name(message: str) -> ExtractedField[str]:
    patterns = (
        r"\b(?:my name is|i am|i'm)\s+([A-Za-z][A-Za-z'-]*(?:\s+[A-Za-z][A-Za-z'-]*){0,1})"
        r"(?=\s+(?:from|at|in|need|looking|budget|call)|[,.]|$)",
        r"\b(?:hi\s+)?im\s+([A-Za-z][A-Za-z'-]*(?:\s+[A-Za-z][A-Za-z'-]*){0,1})"
        r"(?=\s+(?:from|at|in|need|looking|budget|call)|[,.]|$)",
    )
    for pattern in patterns:
        match = re.search(pattern, message, re.IGNORECASE)
        if match:
            name = re.sub(r"\s+", " ", match.group(1)).strip(" .")
            if name and name.split()[0].lower() not in whitespace_stop_words() and len(name) <= 60:
                return ExtractedField(name.title(), Provenance.EXPLICIT)
    return ExtractedField.unknown()


def whitespace_stop_words() -> set[str]:
    return {"from", "at", "in", "with", "need", "looking", "for", "a"}


def extract_phones(message: str) -> Tuple[str, ...]:
    candidates = re.findall(r"(?:\+?\d[\d\s().-]{6,}\d)", message)
    phones = []
    for candidate in candidates:
        digits = re.sub(r"\D", "", candidate)
        if 7 <= len(digits) <= 15:
            normalized = candidate.strip()
            if normalized not in phones:
                phones.append(normalized)
    return tuple(phones)


def extract_company(message: str) -> ExtractedField[str]:
    match = re.search(r"\b(?:run|runs)\s+([A-Z][A-Za-z0-9&.-]*(?:\s+[A-Z][A-Za-z0-9&.-]*)*)", message)
    if match:
        company = match.group(1).strip(" ,.")
        if company and company.lower() not in {"alexandria", "cairo", "our"}:
            return ExtractedField(company, Provenance.EXPLICIT)

    match = re.search(r"\b(?:company is|company called)\s+([A-Z][A-Za-z0-9&.-]*)", message)
    if match:
        return ExtractedField(match.group(1), Provenance.EXPLICIT)
    return ExtractedField.unknown()


def extract_location(message: str) -> ExtractedField[str]:
    match = re.search(
        r"\b(?:in|from)\s+([A-Za-z][A-Za-z'-]*)(?:\s+[A-Za-z][A-Za-z'-]*)?"
        r"(?=\s+(?:need|want|looking|budget|call|can)|[,.]|$)",
        message,
        re.IGNORECASE,
    )
    if match:
        location = match.group(1).strip(" ,.")
        if location:
            first = location.split()[0]
            if first.lower() not in {"an", "our", "a", "the"}:
                return ExtractedField(location.title(), Provenance.EXPLICIT)
    return ExtractedField.unknown()


def extract_industry(message: str) -> ExtractedField[str]:
    lowered = message.lower()
    industry_keywords = (
        ("e-commerce", ("e-commerce", "ecommerce", "online store")),
        ("retail", ("shop", "retail")),
        ("technology", ("software", "technology")),
    )
    for industry, keywords in industry_keywords:
        if any(keyword in lowered for keyword in keywords):
            return ExtractedField(industry, Provenance.INFERRED)
    return ExtractedField.unknown()


def extract_service(message: str) -> ExtractedField[str]:
    lowered = message.lower()
    if "chatbot" in lowered:
        return ExtractedField("AI chatbot", Provenance.EXPLICIT)
    if "crm" in lowered:
        return ExtractedField("CRM solution", Provenance.EXPLICIT)
    if "automation" in lowered:
        return ExtractedField("Automation", Provenance.EXPLICIT)
    return ExtractedField.unknown()


def extract_budget(message: str) -> ExtractedField[Budget]:
    lowered = message.lower()
    uncertain = any(phrase in lowered for phrase in ("not sure", "maybe", "not sure about"))
    if uncertain:
        return ExtractedField(Budget(None, None, None, None, True), Provenance.UNKNOWN)

    currency = "USD" if re.search(r"\$|usd|dollars?", lowered) else None
    range_match = re.search(r"(\d+(?:,\d{3})*(?:\.\d+)?)\s*(?:-|to)\s*(\d+(?:,\d{3})*(?:\.\d+)?)", lowered)
    if range_match:
        minimum = float(range_match.group(1).replace(",", ""))
        maximum = float(range_match.group(2).replace(",", ""))
        period = "monthly" if "monthly" in lowered or "month" in lowered else None
        return ExtractedField(Budget(minimum, maximum, currency, period), Provenance.EXPLICIT)

    dollar_match = re.search(r"\$\s*(\d+(?:,\d{3})*(?:\.\d+)?)", lowered)
    budget_match = re.search(r"\b(?:budget(?:\s+is)?|around)\s*(?:about\s*)?(?:\$|\b)?\s*(\d+(?:,\d{3})*(?:\.\d+)?)", lowered)
    amount_match = dollar_match or budget_match
    if amount_match:
        amount = float(amount_match.group(1).replace(",", ""))
        period = "monthly" if "monthly" in lowered or "month" in lowered else None
        return ExtractedField(Budget(amount, amount, currency, period), Provenance.EXPLICIT)
    return ExtractedField.unknown()


def extract_urgency(message: str) -> ExtractedField[str]:
    lowered = message.lower()
    if re.search(r"\b(?:urgent|urgently|asap|immediately)\b", lowered):
        return ExtractedField("high", Provenance.EXPLICIT)
    if re.search(r"\bnext month\b|\bsoon\b", lowered):
        return ExtractedField("low", Provenance.EXPLICIT)
    return ExtractedField("unknown", Provenance.UNKNOWN)


def extract_purchase_intent(message: str) -> ExtractedField[str]:
    lowered = message.lower()
    if re.search(r"\b(?:need|looking for|want|interested in|pricing)\b", lowered):
        if re.search(r"\b(?:need|want)\b", lowered):
            return ExtractedField("high", Provenance.EXPLICIT)
        return ExtractedField("medium", Provenance.EXPLICIT)
    return ExtractedField("low", Provenance.UNKNOWN)


def extract_inquiry(message: object) -> InquiryExtraction:
    text = validate_inquiry_text(message)
    email, email_issues = extract_email(text)
    ambiguous = []
    if "not sure" in text.lower() or "maybe" in text.lower():
        ambiguous.append("budget")

    return InquiryExtraction(
        customer_name=extract_name(text),
        email=email,
        phones=extract_phones(text),
        company=extract_company(text),
        location=extract_location(text),
        industry=extract_industry(text),
        requested_service=extract_service(text),
        budget=extract_budget(text),
        urgency=extract_urgency(text),
        purchase_intent=extract_purchase_intent(text),
        ambiguous=tuple(ambiguous),
        issues=email_issues,
    )