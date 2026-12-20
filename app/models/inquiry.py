from dataclasses import dataclass, field
from enum import Enum
from typing import Generic, Optional, Tuple, TypeVar


T = TypeVar("T")


class Provenance(str, Enum):
    EXPLICIT = "explicit"
    INFERRED = "inferred"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class ExtractedField(Generic[T]):
    value: Optional[T]
    provenance: Provenance

    @classmethod
    def unknown(cls) -> "ExtractedField[T]":
        return cls(value=None, provenance=Provenance.UNKNOWN)


@dataclass(frozen=True)
class Budget:
    minimum: Optional[float]
    maximum: Optional[float]
    currency: Optional[str]
    period: Optional[str]
    uncertain: bool = False


@dataclass(frozen=True)
class InquiryExtraction:
    customer_name: ExtractedField[str] = field(default_factory=ExtractedField.unknown)
    email: ExtractedField[str] = field(default_factory=ExtractedField.unknown)
    phones: Tuple[str, ...] = ()
    company: ExtractedField[str] = field(default_factory=ExtractedField.unknown)
    location: ExtractedField[str] = field(default_factory=ExtractedField.unknown)
    industry: ExtractedField[str] = field(default_factory=ExtractedField.unknown)
    requested_service: ExtractedField[str] = field(default_factory=ExtractedField.unknown)
    budget: ExtractedField[Budget] = field(default_factory=ExtractedField.unknown)
    urgency: ExtractedField[str] = field(default_factory=ExtractedField.unknown)
    purchase_intent: ExtractedField[str] = field(default_factory=ExtractedField.unknown)
    ambiguous: Tuple[str, ...] = ()
    issues: Tuple[str, ...] = ()