import logging
import re
from collections import Counter
from typing import Any

from app.core.config import get_settings

logger = logging.getLogger(__name__)

# Process-level singletons loaded once per Celery worker (never per request)
_SPACY_NLP = None
_SPACY_LOADED_MODEL: str | None = None
_VADER_ANALYZER = None
_VADER_ATTEMPTED = False

_FILLER_WORDS = {
    "um",
    "uh",
    "erm",
    "hmm",
    "like",
    "basically",
    "actually",
    "literally",
}
_HEDGE_PHRASES = [
    "i guess",
    "maybe",
    "sort of",
    "kind of",
    "i think maybe",
    "not sure",
    "probably",
]
_STOPWORDS = {
    "the", "and", "for", "that", "this", "with", "from", "have", "were", "what",
    "when", "where", "which", "will", "would", "could", "should", "about", "there",
    "their", "they", "them", "been", "being", "into", "more", "some", "very", "just",
    "then", "than", "also", "because", "while", "using", "used", "make", "made",
}


def load_nlp_models() -> tuple[Any | None, Any | None]:
    """Load spaCy and VADER once per worker process."""
    global _SPACY_NLP, _SPACY_LOADED_MODEL, _VADER_ANALYZER, _VADER_ATTEMPTED
    settings = get_settings()

    if _SPACY_NLP is None or _SPACY_LOADED_MODEL != settings.spacy_model:
        try:
            import spacy

            _SPACY_NLP = spacy.load(settings.spacy_model)
            _SPACY_LOADED_MODEL = settings.spacy_model
            logger.info("Loaded spaCy model=%s", settings.spacy_model)
        except Exception as exc:
            logger.warning("spaCy model load failed (%s); keyword extraction degraded", type(exc).__name__)
            _SPACY_NLP = None

    if not _VADER_ATTEMPTED:
        _VADER_ATTEMPTED = True
        try:
            from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer  # type: ignore

            _VADER_ANALYZER = SentimentIntensityAnalyzer()
            logger.info("Loaded VADER sentiment analyzer")
        except Exception as exc:
            logger.warning("VADER unavailable (%s); sentiment marked unavailable", type(exc).__name__)
            _VADER_ANALYZER = None

    return _SPACY_NLP, _VADER_ANALYZER


def _extract_keywords_and_entities(text: str, nlp: Any | None) -> tuple[list[str], list[dict[str, str]]]:
    if not text.strip():
        return [], []

    if nlp is not None:
        doc = nlp(text)
        entities = [
            {"text": ent.text, "label": ent.label_}
            for ent in doc.ents
            if len(ent.text.strip()) > 1
        ][:20]
        candidates: list[str] = []
        for token in doc:
            if (
                token.is_alpha
                and not token.is_stop
                and token.pos_ in {"NOUN", "PROPN", "ADJ", "VERB"}
                and len(token.lemma_) >= 3
            ):
                candidates.append(token.lemma_.lower())
        for chunk in doc.noun_chunks:
            cleaned = chunk.text.strip().lower()
            if 2 <= len(cleaned.split()) <= 3 and len(cleaned) <= 40:
                candidates.append(cleaned)
        top_keywords = [k for k, _ in Counter(candidates).most_common(12)]
        return top_keywords, entities

    # Lightweight regex keyword fallback when spaCy model is not installed
    tokens = [
        t for t in re.findall(r"[a-zA-Z][a-zA-Z0-9_-]{2,}", text.lower())
        if t not in _STOPWORDS and t not in _FILLER_WORDS
    ]
    return [k for k, _ in Counter(tokens).most_common(12)], []


def _compute_sentiment(text: str, analyzer: Any | None) -> dict[str, Any]:
    """VADER sentiment polarity — strictly INFORMATIONAL ONLY, never affects score."""
    if not text.strip():
        return {
            "available": False,
            "informational_only": True,
            "label": "unavailable",
            "compound": None,
            "pos": None,
            "neu": None,
            "neg": None,
        }
    if analyzer is None:
        return {
            "available": False,
            "informational_only": True,
            "label": "unavailable",
            "compound": None,
            "pos": None,
            "neu": None,
            "neg": None,
            "note": "vaderSentiment package not installed in this environment",
        }
    scores = analyzer.polarity_scores(text)
    compound = scores["compound"]
    if compound >= 0.05:
        label = "positive"
    elif compound <= -0.05:
        label = "negative"
    else:
        label = "neutral"
    return {
        "available": True,
        "informational_only": True,
        "label": label,
        "compound": round(compound, 4),
        "pos": round(scores["pos"], 4),
        "neu": round(scores["neu"], 4),
        "neg": round(scores["neg"], 4),
    }


def _compute_confidence_heuristics(
    text: str,
    duration_sec: float | None,
    segments: list[dict[str, Any]] | None,
) -> dict[str, Any]:
    """
    Heuristic fluency/confidence signals derived strictly from transcript & segment timing.
    INFORMATIONAL ONLY — never influences rubric scoring or hiring recommendations.
    """
    words = re.findall(r"\b[a-zA-Z']+\b", text.lower())
    word_count = len(words)
    filler_count = sum(1 for w in words if w in _FILLER_WORDS)
    lowered = text.lower()
    hedge_count = sum(lowered.count(phrase) for phrase in _HEDGE_PHRASES)

    wpm: float | None = None
    if duration_sec and duration_sec > 0 and word_count > 0:
        wpm = round((word_count / duration_sec) * 60.0, 1)

    pause_count = 0
    longest_pause_sec = 0.0
    if segments and len(segments) > 1:
        for prev, curr in zip(segments, segments[1:]):
            gap = float(curr.get("start", 0.0)) - float(prev.get("end", 0.0))
            if gap >= 1.5:
                pause_count += 1
                longest_pause_sec = max(longest_pause_sec, gap)

    filler_ratio = round(filler_count / word_count, 4) if word_count else 0.0
    return {
        "informational_only": True,
        "word_count": word_count,
        "words_per_minute": wpm,
        "filler_count": filler_count,
        "filler_ratio": filler_ratio,
        "hedge_phrase_count": hedge_count,
        "long_pause_count": pause_count,
        "longest_pause_sec": round(longest_pause_sec, 2),
    }


def analyze_transcript(
    transcript_text: str,
    duration_sec: float | None = None,
    segments: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    nlp, vader = load_nlp_models()
    keywords, entities = _extract_keywords_and_entities(transcript_text, nlp)
    sentiment = _compute_sentiment(transcript_text, vader)
    confidence = _compute_confidence_heuristics(transcript_text, duration_sec, segments)
    return {
        "keywords": keywords,
        "entities": entities,
        "sentiment": sentiment,
        "confidence": confidence,
    }
