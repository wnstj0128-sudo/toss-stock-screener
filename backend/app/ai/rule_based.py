from __future__ import annotations

from app.ai.interfaces import FilingSummarizer, NewsClassifier, SentimentAnalyzer, ThemeClassifier


class RuleBasedNewsClassifier(NewsClassifier):
    def classify(self, text: str) -> list[str]:
        mapping = {"실적": "earnings", "계약": "contract", "배당": "dividend"}
        return [label for keyword, label in mapping.items() if keyword in text]


class RuleBasedFilingSummarizer(FilingSummarizer):
    def summarize(self, text: str) -> str:
        return text.strip()[:240]


class RuleBasedSentimentAnalyzer(SentimentAnalyzer):
    def analyze(self, text: str) -> float:
        positive = sum(word in text for word in ("성장", "증가", "수주", "흑자"))
        negative = sum(word in text for word in ("감소", "적자", "하락", "취소"))
        return max(-1.0, min(1.0, (positive - negative) / 4))


class RuleBasedThemeClassifier(ThemeClassifier):
    def classify(self, text: str) -> list[str]:
        themes = {"인공지능": "AI", "로봇": "Robotics", "배터리": "Battery", "바이오": "Bio"}
        return [theme for keyword, theme in themes.items() if keyword in text]
