"""
Confidence scoring for nap detection.
Multi-factor scoring system that combines physiological and contextual signals.
"""

import numpy as np
from typing import Dict, Optional
from dataclasses import dataclass
from .nap_detector import NapCandidate
import logging

logger = logging.getLogger(__name__)


@dataclass
class ConfidenceScore:
    """Detailed confidence score breakdown."""
    overall: float  # 0-100
    level: str  # HIGH, MEDIUM, LOW, VERY_LOW
    category: str  # NAP or REST

    # Component scores (0-100 each)
    physiological_strength: float
    temporal_pattern: float
    data_quality: float
    context_consistency: float
    duration_typicality: float


class ConfidenceScorer:
    """
    Calculate confidence scores for detected naps.

    Scoring factors:
    - Physiological strength: HR drop magnitude, effort level
    - Temporal pattern: Activity before/after (nap signature)
    - Data quality: Signal coverage during candidate period
    - Context consistency: Time of day (post-lunch scores higher)
    - Duration typicality: Typical nap duration (20-90 min)
    """

    # Weight factors for overall score
    WEIGHTS = {
        'physiological_strength': 0.30,
        'temporal_pattern': 0.25,
        'data_quality': 0.20,
        'context_consistency': 0.15,
        'duration_typicality': 0.10,
    }

    def score(self, candidate: NapCandidate) -> ConfidenceScore:
        """
        Calculate confidence score for a nap candidate.

        Args:
            candidate: NapCandidate object to score

        Returns:
            ConfidenceScore with overall and component scores
        """
        scores = {}

        # 1. Physiological Strength (0-100)
        scores['physiological_strength'] = self._score_physiological(candidate)

        # 2. Temporal Pattern (0-100)
        scores['temporal_pattern'] = self._score_temporal_pattern(candidate)

        # 3. Data Quality (0-100)
        scores['data_quality'] = self._score_data_quality(candidate)

        # 4. Context Consistency (0-100)
        scores['context_consistency'] = self._score_context(candidate)

        # 5. Duration Typicality (0-100)
        scores['duration_typicality'] = self._score_duration(candidate)

        # Calculate weighted overall score
        overall = sum(
            scores[factor] * weight
            for factor, weight in self.WEIGHTS.items()
        )

        # Determine confidence level
        level = self._get_confidence_level(overall)

        # Determine category (NAP vs REST)
        category = self._categorize_detection(candidate)

        return ConfidenceScore(
            overall=round(overall, 1),
            level=level,
            category=category,
            physiological_strength=round(scores['physiological_strength'], 1),
            temporal_pattern=round(scores['temporal_pattern'], 1),
            data_quality=round(scores['data_quality'], 1),
            context_consistency=round(scores['context_consistency'], 1),
            duration_typicality=round(scores['duration_typicality'], 1)
        )

    def _score_physiological(self, candidate: NapCandidate) -> float:
        """
        Score based on physiological indicators.

        Higher score for:
        - Greater HR drop from baseline/pre-period
        - Lower physical effort
        """
        score = 0

        # HR drop from pre-period (0-50 points)
        # 10 bpm drop = 50 points, scaled linearly
        if not np.isnan(candidate.hr_drop_from_pre):
            hr_score = min(50, candidate.hr_drop_from_pre * 5)
            score += max(0, hr_score)

        # HR drop from baseline (0-30 points)
        if not np.isnan(candidate.hr_drop_from_baseline):
            baseline_score = min(30, candidate.hr_drop_from_baseline * 3)
            score += max(0, baseline_score)

        # Low effort (0-20 points)
        if not np.isnan(candidate.effort_mean):
            if candidate.effort_mean < 1.0:
                score += 20  # Very low effort
            elif candidate.effort_mean < 1.5:
                score += 12  # Low effort
            elif candidate.effort_mean < 2.0:
                score += 5  # Moderate-low effort

        return min(100, score)

    def _score_temporal_pattern(self, candidate: NapCandidate) -> float:
        """
        Score based on activity pattern before/after.

        Higher score for classic nap signature:
        Active -> Rest (during nap) -> Active
        """
        score = 0

        # Zero steps during nap (25 points)
        if candidate.steps_total == 0:
            score += 25

        # Activity before nap (25 points)
        if candidate.has_activity_before:
            score += 25
        elif candidate.pre_steps_total > 20:
            score += 15

        # Activity after nap (25 points)
        if candidate.has_activity_after:
            score += 25
        elif candidate.post_steps_total > 20:
            score += 15

        # HR recovery after nap (25 points)
        if candidate.hr_rise_to_post > 3:
            score += 25
        elif candidate.hr_rise_to_post > 0:
            score += 10

        # Bonus for full nap signature
        if candidate.nap_signature:
            score = min(100, score + 10)

        return min(100, score)

    def _score_data_quality(self, candidate: NapCandidate) -> float:
        """
        Score based on data completeness.

        Higher score when more signals are available and valid.
        """
        score = 0

        # HR data available (40 points)
        if not np.isnan(candidate.hr_mean):
            score += 40

        # Effort data available (30 points)
        if not np.isnan(candidate.effort_mean):
            score += 30

        # Respiratory rate available (15 points)
        if candidate.rr_mean is not None and not np.isnan(candidate.rr_mean):
            score += 15

        # Context data available (15 points)
        if not np.isnan(candidate.pre_hr_mean) and not np.isnan(candidate.post_hr_mean):
            score += 15

        return min(100, score)

    def _score_context(self, candidate: NapCandidate) -> float:
        """
        Score based on time of day.

        Higher score for typical nap times (post-lunch afternoon).
        """
        hour = candidate.start.hour

        # Prime nap time: 1 PM - 4 PM
        if 13 <= hour <= 16:
            return 100

        # Good nap time: 12 PM - 5 PM
        if 12 <= hour <= 17:
            return 80

        # Acceptable: 10 AM - 6 PM
        if 10 <= hour <= 18:
            return 60

        # Early morning or evening
        if 8 <= hour <= 20:
            return 40

        # Unusual time
        return 20

    def _score_duration(self, candidate: NapCandidate) -> float:
        """
        Score based on nap duration.

        Higher score for typical nap durations.
        """
        duration = candidate.duration_minutes

        # Power nap: 15-30 min
        if 15 <= duration <= 30:
            return 100

        # Short nap: 30-45 min
        if 30 < duration <= 45:
            return 95

        # Full sleep cycle: 45-90 min
        if 45 < duration <= 90:
            return 90

        # Long nap: 90-120 min
        if 90 < duration <= 120:
            return 70

        # Very short: 10-15 min
        if 10 <= duration < 15:
            return 50

        # Too long or too short
        return 30

    def _categorize_detection(self, candidate: NapCandidate) -> str:
        """
        Categorize detection as NAP or REST.

        NAP criteria (must meet at least 2):
        - Has "nap signature" (activity before AND after)
        - HR drop > 10 bpm from pre-period
        - Duration 20-90 minutes (typical nap range)
        - Time of day 12:00-17:00 (prime nap hours)
        - Low HR variance during period (stable sleep HR)
        - HR recovery after nap (HR rises when waking up)

        REST criteria:
        - Meets basic detection thresholds but doesn't qualify as NAP
        - Still valuable for body battery calculation
        """
        criteria_met = 0

        # Criterion 1: Has nap signature (activity before AND after)
        if candidate.nap_signature:
            criteria_met += 1

        # Criterion 2: HR drop > 10 bpm from pre-period
        if not np.isnan(candidate.hr_drop_from_pre) and candidate.hr_drop_from_pre > 10:
            criteria_met += 1

        # Criterion 3: Duration 20-90 minutes (typical nap range)
        if 20 <= candidate.duration_minutes <= 90:
            criteria_met += 1

        # Criterion 4: Time of day 12:00-17:00 (prime nap hours)
        hour = candidate.start.hour
        if 12 <= hour <= 17:
            criteria_met += 1

        # Criterion 5: Low HR variance during period (stable sleep HR)
        # We don't have hr_std directly in NapCandidate, but we can infer stability
        # from the HR drop being significant and sustained
        # A good proxy is: large HR drop + low effort + zero steps = likely stable HR
        if (not np.isnan(candidate.hr_drop_from_pre) and
            candidate.hr_drop_from_pre > 5 and
            not np.isnan(candidate.effort_mean) and
            candidate.effort_mean < 1.0 and
            candidate.steps_total == 0):
            criteria_met += 1

        # Criterion 6: HR recovery after nap (HR rises when waking up)
        # When you wake from sleep, HR typically increases as you become alert/active
        # A rise of 5+ bpm from nap HR to post-nap HR indicates genuine wake-up
        if not np.isnan(candidate.hr_rise_to_post) and candidate.hr_rise_to_post > 5:
            criteria_met += 1

        # Categorize based on criteria met
        # Require at least 3 criteria for NAP classification
        # BUT: If HR recovery is very low (<5 bpm), require 4+ criteria
        # This prevents false positives where there's no clear "waking up" signal
        hr_recovery = candidate.hr_rise_to_post if not np.isnan(candidate.hr_rise_to_post) else 0

        if hr_recovery >= 5:
            # Good HR recovery - 3 criteria is enough
            required_criteria = 3
        else:
            # Low/no HR recovery - need stronger evidence
            required_criteria = 4

        if criteria_met >= required_criteria:
            return "NAP"
        else:
            return "REST"

    def _get_confidence_level(self, score: float) -> str:
        """Convert numeric score to confidence level."""
        if score >= 75:
            return 'HIGH'
        elif score >= 55:
            return 'MEDIUM'
        elif score >= 35:
            return 'LOW'
        else:
            return 'VERY_LOW'


def score_naps(candidates: list, min_confidence: float = 0) -> list:
    """
    Score a list of nap candidates.

    Args:
        candidates: List of NapCandidate objects
        min_confidence: Minimum confidence to include (0-100)

    Returns:
        List of (candidate, score) tuples, sorted by confidence descending
    """
    scorer = ConfidenceScorer()
    scored = []

    for candidate in candidates:
        score = scorer.score(candidate)
        if score.overall >= min_confidence:
            scored.append((candidate, score))

    # Sort by confidence descending
    scored.sort(key=lambda x: x[1].overall, reverse=True)

    return scored
