"""Finding terms and spellings in a line: no database or network needed."""

import asyncio
from datetime import UTC, datetime

from likho_language.__main__ import count_lines
from likho_language.usage import Matcher, heard_at
from likho_language.vocabulary import _clean


class TestMatcher:
    def test_finds_whole_words_and_phrases(self) -> None:
        matcher = Matcher([("herb", "त्रिफला"), ("when", "कल तक"), ("en", "Triphala")])
        assert matcher.find("ऑर्डर कल तक आएगा, त्रिफला लीजिए") == {"herb", "when"}
        assert matcher.find("Triphala lijiye") == {"en"}

    def test_a_term_inside_a_longer_word_is_not_a_hit(self) -> None:
        matcher = Matcher([("short", "त्रिफल")])
        assert matcher.find("त्रिफला लीजिए") == set()  # the vowel sign makes it another word
        assert matcher.find("त्रिफल लीजिए") == {"short"}

    def test_each_entry_is_found_on_its_own(self) -> None:
        matcher = Matcher([("one", "Triphala"), ("two", "Triphala Churna")])
        assert matcher.find("Triphala Churna lijiye") == {"one", "two"}

    def test_latin_matches_regardless_of_case_and_next_to_punctuation(self) -> None:
        matcher = Matcher([("en", "Triphala")])
        assert matcher.find("triphala, please") == {"en"}
        assert matcher.find("TRIPHALA.") == {"en"}
        assert matcher.find("Triphalax") == set()
        assert matcher.find("xTriphala") == set()

    def test_whitespace_is_normalised_on_both_sides(self) -> None:
        matcher = Matcher([("when", "कल   तक")])
        assert matcher.find("ऑर्डर कल\tतक  आएगा") == {"when"}

    def test_nothing_to_find(self) -> None:
        assert Matcher([]).find("कुछ भी") == set()
        assert len(Matcher([("blank", "   ")])) == 0
        assert Matcher([("herb", "त्रिफला")]).find("") == set()

    def test_a_nukta_letter_matches_precomposed_or_as_base_plus_nukta(self) -> None:
        matcher = Matcher([("big", "बड़ा")])  # बड़ा, ड़ as U+095C
        assert matcher.find("बड़ा ऑर्डर") == {"big"}  # ड + nukta
        assert matcher.find("बड़ा") == {"big"}


def test_vocabulary_sources_and_terms_are_stored_in_nfc() -> None:
    assert _clean("  पढ़ाई ", "term") == "पढ़ाई"  # पढ़ाई: ढ + nukta
    assert _clean("पढ़ाई", "source") == "पढ़ाई"


class _FlakyPublisher:
    """NATS down at boot: the first connect fails, the second works."""

    def __init__(self) -> None:
        self.js: object = None
        self.connects = 0

    async def connect(self, timeout_seconds: float = 0.0) -> None:
        self.connects += 1
        if self.connects == 1:
            raise OSError("nats: no servers available for connection")
        self.js = object()


class _Consumer:
    starts = 0

    def __init__(self, js: object, stop: asyncio.Event) -> None:
        self.js, self.stop, self.ran = js, stop, False

    async def start(self) -> None:
        _Consumer.starts += 1
        if _Consumer.starts == 1:
            raise RuntimeError("stream LIKHO_LIVE not found yet")

    async def run(self, stop: asyncio.Event) -> None:
        self.ran = True
        stop.set()


async def test_the_segment_consumer_starts_once_nats_comes_up() -> None:
    publisher, stop, made = _FlakyPublisher(), asyncio.Event(), []
    _Consumer.starts = 0

    def make(js: object) -> _Consumer:
        made.append(_Consumer(js, stop))
        return made[-1]

    await asyncio.wait_for(count_lines(publisher, make, stop, first_wait=0.01), timeout=5)  # type: ignore[arg-type]

    assert publisher.connects == 2  # connected once, after one failure, and not again
    assert _Consumer.starts == 2  # start() tried again after it failed
    assert made[-1].ran and made[-1].js is publisher.js


async def test_trying_to_count_lines_ends_when_the_service_stops() -> None:
    class Down(_FlakyPublisher):
        async def connect(self, timeout_seconds: float = 0.0) -> None:
            self.connects += 1
            raise OSError("nats: no servers available for connection")

    publisher, stop = Down(), asyncio.Event()
    task = asyncio.create_task(count_lines(publisher, lambda js: None, stop, first_wait=0.01))  # type: ignore[arg-type]
    await asyncio.sleep(0.1)
    stop.set()
    await asyncio.wait_for(task, timeout=2)
    assert publisher.connects >= 2  # kept trying until told to stop


class TestHeardAt:
    def test_the_events_time_is_used(self) -> None:
        assert heard_at({"time": "2026-10-05T07:00:00Z"}) == datetime(2026, 10, 5, 7, tzinfo=UTC)
        assert heard_at({"time": "2026-10-05T07:00:00.123+00:00"}).microsecond == 123000

    def test_otherwise_now(self) -> None:
        before = datetime.now(UTC)
        assert heard_at({}) >= before
        assert heard_at({"time": "yesterday"}) >= before
