"""Focused tests for game rules, persistence, and participant access."""
from decimal import Decimal
from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.expenses.models import Group, GroupMember
from .models import (
    AliasGameState, DareCard, GameSession, PriceGuess, PriceItem, PriceRound,
    QuizAnswer, QuizQuestion, QuizResult, QuizRound, RouletteSpin, WhoQuestion, WhoVote,
)
from .utils import pick_roulette_user


class GamesTests(TestCase):
    def setUp(self):
        self.users = [User.objects.create_user(f"u{i}") for i in range(1, 4)]
        self.u1, self.u2, self.u3 = self.users
        self.group = Group.objects.create(name="G", owner=self.u1)
        for user in self.users:
            GroupMember.objects.create(group=self.group, user=user)
        self.client.force_login(self.u1)

    def test_catalog_exposes_all_games_and_group_links(self):
        response = self.client.get(reverse("games:catalog"))
        self.assertEqual(response.status_code, 200)
        for game in ("roulette", "quiz", "price", "alias", "truthdare", "who"):
            self.assertContains(response, f'data-game="{game}"')
            self.assertContains(response, reverse(f"games:{game}", args=[self.group.pk]))

    def test_roulette_spin_is_participant_based_and_restart_clears_history(self):
        url = reverse("games:roulette", args=[self.group.pk])
        self.assertEqual(self.client.get(url).status_code, 200)
        response = self.client.post(url, {"action": "spin"})
        self.assertEqual(response.status_code, 200)
        self.assertIn(response.json()["chosen_id"], [user.pk for user in self.users])
        self.assertEqual(RouletteSpin.objects.count(), 1)
        response = self.client.post(url, {"action": "restart"})
        self.assertTrue(response.json()["restarted"])
        self.assertEqual(RouletteSpin.objects.count(), 0)

    def test_roulette_selection_is_uniform_and_ignores_past_spins(self):
        RouletteSpin.objects.create(group=self.group, chosen_user=self.u1)
        RouletteSpin.objects.create(group=self.group, chosen_user=self.u1)
        RouletteSpin.objects.create(group=self.group, chosen_user=self.u2)
        members = list(self.group.members.all())
        with patch("apps.games.utils.random.choice", return_value=self.u3) as choice:
            response = self.client.post(
                reverse("games:roulette", args=[self.group.pk]), {"action": "spin"},
            )
        choice.assert_called_once_with([member.user for member in members])
        self.assertEqual(response.json()["chosen_id"], self.u3.pk)
        self.assertEqual(RouletteSpin.objects.filter(group=self.group, chosen_user=self.u1).count(), 2)

    def test_quiz_answers_are_timed_scored_and_persisted(self):
        for i in range(10):
            QuizQuestion.objects.create(
                text_ky=f"ky{i}", text_ru=f"ru{i}", text_en=f"en{i}",
                option_a="one", option_b="two", option_c="three", option_d="four",
                correct="a",
            )
        url = reverse("games:quiz", args=[self.group.pk])
        self.client.get(url)
        session = GameSession.objects.get(game_type="quiz", created_by=self.u1)
        rounds = list(QuizRound.objects.filter(session=session).order_by("position"))
        self.assertEqual(len(rounds), 10)
        for item in rounds:
            response = self.client.post(url, {
                "session_id": session.pk, "position": item.position, "answer": "a",
            })
            self.assertEqual(response.status_code, 200)
        self.assertEqual(QuizAnswer.objects.filter(session=session, correct=True).count(), 10)
        self.assertEqual(QuizResult.objects.get(session=session, user=self.u1).score, 10)
        session.refresh_from_db()
        self.assertEqual(session.status, "finished")

    def test_quiz_rejects_an_answer_for_a_future_question(self):
        for i in range(10):
            QuizQuestion.objects.create(
                text_ky=f"ky{i}", text_ru=f"ru{i}", text_en=f"en{i}",
                option_a="a", option_b="b", option_c="c", option_d="d", correct="a",
            )
        url = reverse("games:quiz", args=[self.group.pk])
        self.client.get(url)
        session = GameSession.objects.get(game_type="quiz")
        response = self.client.post(url, {"session_id": session.pk, "position": 11, "answer": "a"})
        self.assertEqual(response.status_code, 404)

    def test_quiz_refresh_preserves_answers_and_current_question(self):
        for i in range(10):
            QuizQuestion.objects.create(
                text_ky=f"ky{i}", text_ru=f"ru{i}", text_en=f"en{i}",
                option_a="one", option_b="two", option_c="three", option_d="four",
                correct="a",
            )
        url = reverse("games:quiz", args=[self.group.pk])
        self.client.get(url)
        session = GameSession.objects.get(game_type="quiz")
        self.client.post(url, {"session_id": session.pk, "position": 1, "answer": "a"})
        response = self.client.get(url)
        session.refresh_from_db()
        self.assertEqual(session.current_round, 1)
        self.assertEqual(QuizAnswer.objects.filter(session=session).count(), 1)
        self.assertContains(response, "initialPosition = 1")

    def test_quiz_rejects_answer_after_server_deadline(self):
        [
            QuizQuestion.objects.create(
                text_ky=f"ky{i}", text_ru=f"ru{i}", text_en=f"en{i}",
                option_a="one", option_b="two", option_c="three", option_d="four",
                correct="a",
            ) for i in range(10)
        ]
        url = reverse("games:quiz", args=[self.group.pk])
        self.client.get(url)
        session = GameSession.objects.get(game_type="quiz")
        quiz_round = QuizRound.objects.get(session=session, position=1)
        with patch("apps.games.views.timezone.now", return_value=quiz_round.started_at + timedelta(seconds=21)):
            response = self.client.post(url, {
                "session_id": session.pk, "position": 1, "answer": "a",
            })
        self.assertFalse(response.json()["correct"])
        self.assertEqual(QuizAnswer.objects.get(session=session).answer, "")

    def test_price_guesses_are_saved_and_closest_guess_wins(self):
        item = PriceItem.objects.create(
            name_ky="x", name_ru="item", name_en="item", price=Decimal("100"),
        )
        url = reverse("games:price", args=[self.group.pk])
        self.client.get(url)
        session = GameSession.objects.get(game_type="price")
        self.assertEqual(PriceRound.objects.get(session=session).item, item)
        for user, guess in zip(self.users, ("80", "99", "120")):
            self.client.force_login(user)
            response = self.client.post(url, {"session_id": session.pk, "guess": guess})
            self.assertEqual(response.status_code, 200)
        self.assertEqual(PriceGuess.objects.filter(session=session).count(), 3)
        self.assertEqual(Decimal(response.json()["results"][0]["guess"]), Decimal("99"))
        self.assertTrue(response.json()["results"][0]["winner"])

    def test_alias_correct_answer_scores_for_current_team(self):
        from .models import WordCard
        WordCard.objects.create(word_ky="к", word_ru="слово", word_en="word")
        url = reverse("games:alias", args=[self.group.pk])
        self.client.get(url)
        session = GameSession.objects.get(game_type="alias")
        self.assertEqual(session.alias_state.active_team, 1)
        response = self.client.post(url, {"action": "correct", "session_id": session.pk})
        self.assertEqual(response.json()["team_a_score"], 1)
        self.assertEqual(AliasGameState.objects.get(session=session).team_a_score, 1)

    def test_alias_late_answer_only_switches_team_without_scoring(self):
        from .models import WordCard
        WordCard.objects.create(word_ky="к", word_ru="слово", word_en="word")
        url = reverse("games:alias", args=[self.group.pk])
        self.client.get(url)
        session = GameSession.objects.get(game_type="alias")
        state = session.alias_state
        state.turn_started_at = timezone.now() - timedelta(seconds=61)
        state.save(update_fields=["turn_started_at"])
        response = self.client.post(url, {"action": "correct", "session_id": session.pk})
        self.assertEqual(response.json()["team"], 2)
        self.assertEqual(response.json()["team_a_score"], 0)
        self.assertEqual(response.json()["team_b_score"], 0)

    def test_truth_dare_turn_moves_between_group_members(self):
        DareCard.objects.create(kind="truth", text_ky="ky", text_ru="truth", text_en="truth")
        url = reverse("games:truthdare", args=[self.group.pk])
        self.client.get(url)
        session = GameSession.objects.get(game_type="truthdare")
        response = self.client.post(url, {"action": "draw", "kind": "truth", "session_id": session.pk})
        self.assertEqual(response.json()["card"], "truth")
        self.assertEqual(session.truthdare_turns.count(), 1)
        self.assertEqual(self.client.post(url, {"action": "next", "session_id": session.pk}).json()["next_player"], "u2")
        self.client.force_login(self.u2)
        self.assertEqual(self.client.post(url, {"action": "draw", "kind": "truth", "session_id": session.pk}).status_code, 200)

    def test_who_vote_is_once_per_round_non_self_and_returns_winner(self):
        question = WhoQuestion.objects.create(text_ky="ky", text_ru="Who?", text_en="Who?")
        url = reverse("games:who", args=[self.group.pk])
        self.client.get(url)
        session = GameSession.objects.get(game_type="who")
        round_obj = session.who_rounds.get()
        self.assertEqual(round_obj.question, question)
        self.assertEqual(self.client.post(url, {
            "round": 1, "target_id": self.u1.pk, "session_id": session.pk,
        }).status_code, 400)
        first = self.client.post(url, {"round": 1, "target_id": self.u2.pk, "session_id": session.pk})
        self.assertTrue(first.json()["accepted"])
        self.assertEqual(self.client.post(url, {
            "round": 1, "target_id": self.u3.pk, "session_id": session.pk,
        }).status_code, 409)
        self.client.force_login(self.u2)
        second = self.client.post(url, {"round": 1, "target_id": self.u3.pk, "session_id": session.pk})
        self.assertFalse(second.json()["complete"])
        self.client.force_login(self.u3)
        third = self.client.post(url, {"round": 1, "target_id": self.u2.pk, "session_id": session.pk})
        self.assertTrue(third.json()["complete"])
        self.assertEqual(WhoVote.objects.filter(session=session, round=1).count(), 3)

    def test_quiz_question_text_fallback_and_roulette_utility(self):
        question = QuizQuestion.objects.create(
            text_ky="к", text_ru="р", text_en="e", option_a="1", option_b="2",
            option_c="3", option_d="4", correct="a",
        )
        self.assertEqual(question.text("ru"), "р")
        self.assertEqual(question.text("xx"), "р")
        chosen = pick_roulette_user(list(self.group.members.all()))
        self.assertIn(chosen, self.users)
