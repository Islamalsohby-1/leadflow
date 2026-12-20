class LeadFlowError(Exception):
    """Base exception for LeadFlow application errors."""


class InvalidInquiryInputError(LeadFlowError):
    """Raised when an inquiry cannot be processed as text."""


class ExtractionError(LeadFlowError):
    """Raised when extraction cannot be completed reliably."""