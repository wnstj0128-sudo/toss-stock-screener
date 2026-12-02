from __future__ import annotations

from abc import ABC, abstractmethod


class NewsClassifier(ABC):
    @abstractmethod
    def classify(self, text: str) -> list[str]: ...


class FilingSummarizer(ABC):
    @abstractmethod
    def summarize(self, text: str) -> str: ...


class SentimentAnalyzer(ABC):
    @abstractmethod
    def analyze(self, text: str) -> float: ...


class ThemeClassifier(ABC):
    @abstractmethod
    def classify(self, text: str) -> list[str]: ...
