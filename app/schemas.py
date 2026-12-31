"""The shape of a case going in and of a result coming out."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.config import ProviderName
from app.signs import SIGNS, unticked_signs


class Nabz(BaseModel):
    """Pulse quality as felt by the practitioner. Empty means not examined."""

    size: Literal["", "large", "moderate", "small"] = ""
    strength: Literal["", "strong", "moderate", "weak"] = ""
    speed: Literal["", "fast", "moderate", "slow"] = ""
    consistency: Literal["", "hard", "moderate", "soft"] = ""
    fullness: Literal["", "full", "moderate", "empty"] = ""
    warmth: Literal["", "hot", "moderate", "cold"] = ""
    interval: Literal["", "short", "moderate", "long"] = ""
    regularity: Literal["", "regular", "irregular"] = ""
    rhythm: Literal["", "normal", "abnormal"] = ""


class CaseInput(BaseModel):
    # Limits only catch typing mistakes. They are not medical rules.
    age_years: float = Field(ge=0, le=120)
    sex: Literal["female", "male"]
    weight_kg: float = Field(gt=0, le=400)
    pregnancy: Literal[
        "no", "pregnant", "recently gave birth", "breastfeeding", "unknown", "not applicable"
    ]

    pulse_bpm: int = Field(ge=20, le=300)
    temperature_c: float = Field(ge=25, le=45)
    systolic: int = Field(ge=40, le=300)
    diastolic: int = Field(ge=20, le=200)

    main_complaint: str = Field(min_length=3, max_length=500)
    duration: str = Field(min_length=1, max_length=100)
    other_symptoms: str = Field(default="", max_length=3000)

    # Required, so that an empty list means someone asked and found nothing.
    danger_signs: list[str]

    # Required, so that "none" is an answer someone gave and not a gap.
    allergies: str = Field(min_length=1, max_length=500)
    current_medicines: str = Field(min_length=1, max_length=1000)
    kidney_or_liver_disease: str = Field(min_length=1, max_length=500)

    nabz: Nabz = Field(default_factory=Nabz)
    mizaj: str = Field(default="", max_length=200)
    urine_and_stool: str = Field(default="", max_length=500)
    sleep_and_diet: str = Field(default="", max_length=500)

    @model_validator(mode="after")
    def check_blood_pressure(self):
        if self.diastolic >= self.systolic:
            raise ValueError("The lower BP number must be below the upper one.")
        return self

    @model_validator(mode="after")
    def check_danger_signs(self):
        unknown = [sign for sign in self.danger_signs if sign not in SIGNS]
        if unknown:
            raise ValueError(f"Unknown danger signs: {', '.join(unknown)}")
        text = f"{self.main_complaint}. {self.other_symptoms}"
        found = unticked_signs(text, self.danger_signs)
        if found:
            raise ValueError(
                f"The notes mention: {', '.join(found)}. Tick the matching danger sign, "
                f"or write that it is absent, for example 'no {found[0]}'."
            )
        return self


class CaseRequest(BaseModel):
    case: CaseInput
    invented_case: Literal[True] = Field(
        description="Confirms that this is not a real patient."
    )
    provider: ProviderName | None = Field(
        default=None, description="Leave out to use LLM_PROVIDER."
    )


class StrictModel(BaseModel):
    # Strict structured output needs every field required and no extra ones. A default
    # is only for cases saved before the field existed.
    model_config = ConfigDict(extra="forbid", json_schema_serialization_defaults_required=True)


class Diagnosis(StrictModel):
    unani_term: str
    modern_equivalent: str
    likelihood: Literal["high", "medium", "low"]
    findings_for: list[str]
    findings_against: list[str]
    sources: list[int] = []  # numbers of the book passages that support it


class Remedy(StrictModel):
    # There is deliberately no dose. Doses will come from a verified formulary.
    name: str
    kind: Literal["single drug", "compound", "regimen"]
    reason: str


class CaseResult(StrictModel):
    diagnoses: list[Diagnosis]
    remedies: list[Remedy]
    diet_advice: list[str]
    things_to_avoid: list[str]
    warnings: list[str]
    missing_information: list[str]


class UrgentFinding(BaseModel):
    rule: str
    reason: str
    action: str


class BlockedRemedy(BaseModel):
    name: str
    reasons: list[str]


class BookPassage(BaseModel):
    book: str
    folder: str
    chapter: str
    english: str
    roman: str = ""  # the Unani name in Roman letters
    section: str
    pages: list[int]
    text: str
    checked: bool  # an Urdu reader compared the text with the page
    hard_to_read: bool
    risky: list[str]


class Checks(BaseModel):
    """What the fixed rules found. The LLM cannot change this part."""

    urgent: list[UrgentFinding] = []
    blocked: list[BlockedRemedy] = []
    notes: list[str] = []
    passages: list[BookPassage] = []  # source 1 is the first one


class SavedCase(BaseModel):
    id: int
    created_at: str
    provider: ProviderName
    model: str
    case: dict  # as entered; older cases may lack newer fields
    result: CaseResult
    checks: Checks
