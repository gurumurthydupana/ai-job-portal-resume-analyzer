"""The same schema guides Gemini and validates its JSON response locally."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints


ShortText = Annotated[str, StringConstraints(min_length=1, max_length=120)]
Detail = Annotated[str, StringConstraints(min_length=1, max_length=300)]


class _StrictModel(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True, str_strip_whitespace=True)


class JobRequirement(_StrictModel):
    requirement: ShortText
    job_evidence: Detail


class SupportedMatch(JobRequirement):
    resume_evidence: Detail
    explanation: Detail


class SemanticMatching(_StrictModel):
    matched: list[SupportedMatch] = Field(max_length=12)
    partially_matched: list[SupportedMatch] = Field(max_length=12)
    missing: list[JobRequirement] = Field(max_length=12)


class FeedbackSuggestion(_StrictModel):
    resume_evidence: Detail
    suggestion: Detail


class KeywordSuggestion(FeedbackSuggestion):
    keyword: ShortText


class ResumeFeedback(_StrictModel):
    professional_summary: list[FeedbackSuggestion] = Field(max_length=2)
    project_descriptions: list[FeedbackSuggestion] = Field(max_length=2)
    bullet_points: list[FeedbackSuggestion] = Field(max_length=2)
    technical_skills: list[FeedbackSuggestion] = Field(max_length=2)
    keywords: list[KeywordSuggestion] = Field(max_length=4)


class SkillGapRecommendation(_StrictModel):
    requirement: ShortText
    priority: Literal['high', 'medium', 'low']
    topics: list[ShortText] = Field(min_length=1, max_length=4)
    practice: Detail


class ResumeInsights(_StrictModel):
    semantic_matching: SemanticMatching
    resume_feedback: ResumeFeedback
    skill_gap_recommendations: list[SkillGapRecommendation] = Field(max_length=5)
