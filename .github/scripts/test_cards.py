"""Test cases for the profile cards. Run: python3 .github/scripts/test_cards.py"""
import datetime as dt
import unittest
from unittest.mock import patch
from xml.dom import minidom

import cards


def run_of(start, counts):
    first = dt.date.fromisoformat(start)
    return [((first + dt.timedelta(days=i)).isoformat(), c) for i, c in enumerate(counts)]


def history_at(now, counts):
    """Build the history the way GitHub sends it, for a given moment and {date: count}."""
    def answer(text, **_):
        years = {}
        for y in range(2026, now.year + 1):
            day, days = dt.date(y, 1, 1), []
            while day.year == y:
                days.append({"date": day.isoformat(), "contributionCount": counts.get(day.isoformat(), 0)})
                day += dt.timedelta(days=1)
            total = sum(d["contributionCount"] for d in days)
            years[f"y{y}"] = {
                "totalCommitContributions": total, "restrictedContributionsCount": 0,
                "totalPullRequestReviewContributions": 0,
                "contributionCalendar": {"totalContributions": total, "weeks": [{"contributionDays": days}]},
            }
        return years

    with patch.object(cards, "query", answer), patch.object(cards, "local_now", lambda: now):
        history = cards.fetch_history([2026])
        cards.check(history)
        return history, cards.streaks(history["days"]), cards.streak_card("dark", history, False)


def at(text):
    return dt.datetime.fromisoformat(text).replace(tzinfo=cards.ZONE)


class Streaks(unittest.TestCase):
    def test_work_today_adds_a_day(self):
        self.assertEqual(cards.streaks(run_of("2026-12-29", [1, 2, 3]))[0][0], 3)

    def test_no_work_yet_today_keeps_the_streak(self):
        self.assertEqual(cards.streaks(run_of("2026-12-29", [1, 2, 0]))[0][0], 2)

    def test_a_full_missed_day_resets_the_streak(self):
        self.assertEqual(cards.streaks(run_of("2026-12-29", [1, 0, 0]))[0][0], 0)

    def test_many_contributions_in_one_day_count_once(self):
        self.assertEqual(cards.streaks(run_of("2026-12-31", [50]))[0][0], 1)

    def test_longest_streak_is_remembered(self):
        current, longest = cards.streaks(run_of("2026-12-01", [1, 1, 1, 0, 1]))
        self.assertEqual((current[0], longest[0]), (1, 3))


class NewYear(unittest.TestCase):
    work = {"2026-12-30": 2, "2026-12-31": 3}

    def test_streak_continues_into_january(self):
        history, (current, _), svg = history_at(at("2027-01-01T10:00"), {**self.work, "2027-01-01": 4})
        self.assertEqual((current[0], history["today"], history["total"]), (3, 4, 9))
        self.assertEqual(history["months"][-1], (dt.date(2027, 1, 1), 4))
        self.assertIn("Dec 30 – Jan 1", svg)
        self.assertIn("4 today", svg)

    def test_january_1_without_work_keeps_december_streak(self):
        history, (current, _), _ = history_at(at("2027-01-01T10:00"), self.work)
        self.assertEqual((current[0], history["today"]), (2, 0))

    def test_streak_ends_after_a_missed_january_1(self):
        _, (current, _), _ = history_at(at("2027-01-02T10:00"), self.work)
        self.assertEqual(current[0], 0)


class Cards(unittest.TestCase):
    def test_time_is_addis_ababa(self):
        self.assertEqual(cards.local_now().utcoffset(), dt.timedelta(hours=3))

    def test_trophy_rank_goes_up_at_its_level(self):
        rank = lambda n: cards.RANKS[cards.pick_trophies({"Pull requests": n})[0][0]]
        self.assertEqual((rank(9), rank(10)), ("C", "B"))

    def test_wrong_totals_are_not_published(self):
        history, _, _ = history_at(at("2027-01-01T10:00"), {"2026-12-31": 3})
        history["total"] += 1
        with self.assertRaises(AssertionError):
            cards.check(history)

    def test_cards_are_valid_images(self):
        history, _, _ = history_at(at("2027-01-01T10:00"), {"2026-12-31": 3})
        for small in (False, True):
            for art in (cards.streak_card("dark", history, small), cards.months_card("light", history, small)):
                minidom.parseString(art)


if __name__ == "__main__":
    unittest.main(verbosity=2)
