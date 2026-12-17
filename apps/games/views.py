"""Views and game actions for group games."""
import random
from datetime import timedelta
from decimal import Decimal, InvalidOperation
from urllib.parse import quote

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import IntegrityError, transaction
from django.db.models import Count
from django.http import JsonResponse, HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from apps.expenses.models import Group
from .models import (
    AliasGameState, DareCard, GameSession, PriceGuess, PriceItem, PriceRound,
    QuizAnswer, QuizQuestion, QuizResult, QuizRound, RouletteSpin,
    TruthDareTurn, WhoQuestion, WhoRound, WhoVote, WordCard,
)
from .utils import pick_roulette_user

INACTIVITY_MINUTES = 15
QUIZ_SECONDS = 20
ALIAS_SECONDS = 60
ROUND_COUNT = 10
PRICE_ROUND_COUNT = 5


def _lang(request):
    return getattr(getattr(request.user, "profile", None), "language", "ru") or "ru"


def _member_group_or_403(request, group_id):
    group = get_object_or_404(Group, pk=group_id)
    if not group.members.filter(user=request.user).exists():
        return None, HttpResponseForbidden(_("Нет доступа"))
    return group, None


def _active_session(group, game_type, user=None):
    """Reuse a live shared session, except quizzes which are participant-specific."""
    sessions = GameSession.objects.filter(group=group, game_type=game_type, status="active")
    if user is not None:
        sessions = sessions.filter(created_by=user)
    session = sessions.first()
    if session and timezone.now() - session.last_activity <= timedelta(minutes=INACTIVITY_MINUTES):
        return session
    if session:
        session.status = "finished"
        session.save(update_fields=["status"])
    return GameSession.objects.create(
        group=group, game_type=game_type, status="active", created_by=user or group.owner,
        current_round=1 if game_type in ("price", "who", "truthdare") else 0,
    )


def _session_for_group(request, group, session_id, game_type):
    session = get_object_or_404(GameSession, pk=session_id, group=group, game_type=game_type)
    _finish_stale(session)
    if session.status != "active":
        return None
    return session


def _finish_stale(session):
    if session.status == "active" and timezone.now() - session.last_activity > timedelta(minutes=INACTIVITY_MINUTES):
        session.status = "finished"
        session.save(update_fields=["status"])


def _member_name(user):
    return user.first_name or user.username


@login_required
def game_catalog(request):
    return render(request, "games/catalog.html")


@login_required
def game_roulette(request, group_id):
    """Choose one group participant at random and retain the result history."""
    group, err = _member_group_or_403(request, group_id)
    if err:
        return err
    members = list(group.members.select_related("user"))
    if len(members) < 3:
        messages.warning(request, _("Для этой игры нужно минимум 3 участника"))
        return redirect("games:catalog")
    if request.method == "POST":
        if request.POST.get("action") == "restart":
            RouletteSpin.objects.filter(group=group).delete()
            return JsonResponse({"restarted": True})
        chosen = pick_roulette_user(members)
        RouletteSpin.objects.create(group=group, chosen_user=chosen)
        return JsonResponse({
            "chosen": _member_name(chosen), "chosen_id": chosen.pk,
            "index": next(i for i, member in enumerate(members) if member.user_id == chosen.pk),
        })
    stats = [
        {"user": member.user, "count": RouletteSpin.objects.filter(group=group, chosen_user=member.user).count()}
        for member in members
    ]
    return render(request, "games/roulette.html", {"group": group, "members": members, "stats": stats})


def _quiz_payload(round_obj, lang):
    question = round_obj.question
    return {
        "id": question.pk, "position": round_obj.position, "text": question.text(lang),
        "options": {
            "a": question.option("a", lang), "b": question.option("b", lang),
            "c": question.option("c", lang), "d": question.option("d", lang),
        },
    }


@login_required
def game_quiz(request, group_id):
    """A participant-specific 10-question quiz with server-checked 20-second answers."""
    group, err = _member_group_or_403(request, group_id)
    if err:
        return err
    lang = _lang(request)
    if request.method == "POST":
        session = _session_for_group(request, group, request.POST.get("session_id"), "quiz")
        if session is None or session.created_by_id != request.user.pk:
            return JsonResponse({"error": "quiz_not_active"}, status=409)
        try:
            position = int(request.POST.get("position", ""))
        except ValueError:
            return JsonResponse({"error": "invalid_question"}, status=400)
        round_obj = get_object_or_404(QuizRound, session=session, position=position)
        if position != session.current_round + 1:
            return JsonResponse({"error": "out_of_order"}, status=409)
        if QuizAnswer.objects.filter(session=session, user=request.user, question=round_obj.question).exists():
            return JsonResponse({"error": "already_answered"}, status=409)
        elapsed = (timezone.now() - round_obj.started_at).total_seconds()
        answer = request.POST.get("answer", "").lower()
        if elapsed > QUIZ_SECONDS:
            answer = ""
        if answer not in {"a", "b", "c", "d"}:
            answer = ""
        correct = bool(answer) and round_obj.question.correct == answer
        QuizAnswer.objects.create(
            session=session, user=request.user, question=round_obj.question,
            answer=answer, correct=correct,
        )
        session.current_round = position
        session.last_activity = timezone.now()
        session.save(update_fields=["current_round", "last_activity"])
        if position >= session.quiz_rounds.count():
            score = session.quiz_answers.filter(user=request.user, correct=True).count()
            QuizResult.objects.update_or_create(
                session=session, user=request.user,
                defaults={"score": score, "total": session.quiz_rounds.count()},
            )
            session.status = "finished"
            session.save(update_fields=["status"])
            return JsonResponse({"correct": correct, "right": round_obj.question.correct, "finished": True, "score": score})
        next_round = session.quiz_rounds.get(position=position + 1)
        next_round.started_at = timezone.now()
        next_round.save(update_fields=["started_at"])
        return JsonResponse({"correct": correct, "right": round_obj.question.correct, "finished": False})

    session = GameSession.objects.filter(
        group=group, game_type="quiz", created_by=request.user, status="active",
    ).first()
    if session and timezone.now() - session.last_activity > timedelta(minutes=INACTIVITY_MINUTES):
        session.status = "finished"
        session.save(update_fields=["status"])
        session = None
    data = []
    initial_position = 0
    initial_score = 0
    initial_seconds = QUIZ_SECONDS
    if session and session.quiz_rounds.exists():
        rounds = list(session.quiz_rounds.select_related("question"))
    else:
        questions = list(QuizQuestion.objects.all())
        random.shuffle(questions)
        questions = questions[:ROUND_COUNT] if len(questions) >= ROUND_COUNT else []
        session = None
        rounds = []
        if questions:
            session = _active_session(group, "quiz", request.user)
            session.current_round = 0
            session.save(update_fields=["current_round"])
            session.quiz_rounds.all().delete()
            QuizAnswer.objects.filter(session=session).delete()
            now = timezone.now()
            rounds = [
                QuizRound.objects.create(session=session, question=question, position=position, started_at=now)
                for position, question in enumerate(questions, 1)
            ]
    if session:
        data = [_quiz_payload(item, lang) for item in rounds]
        initial_position = session.current_round
        initial_score = session.quiz_answers.filter(user=request.user, correct=True).count()
        current_round = next((item for item in rounds if item.position == initial_position + 1), None)
        if current_round:
            elapsed = int((timezone.now() - current_round.started_at).total_seconds())
            initial_seconds = max(0, QUIZ_SECONDS - elapsed)
    leaderboard = QuizResult.objects.filter(session__group=group).select_related("user").order_by("-score", "created_at")[:10]
    return render(request, "games/quiz.html", {
        "group": group, "questions": data, "leaderboard": leaderboard,
        "session": session, "seconds": QUIZ_SECONDS, "initial_position": initial_position,
        "initial_score": initial_score, "initial_seconds": initial_seconds,
    })


def _price_results(session, price_round):
    guesses = list(PriceGuess.objects.filter(
        session=session, item=price_round.item, round=price_round.round
    ).select_related("user"))
    results = sorted(guesses, key=lambda guess: (abs(guess.guess - price_round.item.price), guess.pk))
    closest = abs(results[0].guess - price_round.item.price) if results else None
    return [{
        "name": _member_name(guess.user),
        "guess": str(guess.guess),
        "score": round(float(100 / (1 + abs(guess.guess - price_round.item.price) / max(price_round.item.price, Decimal("1")))), 1),
        "winner": abs(guess.guess - price_round.item.price) == closest,
    } for guess in results]


@login_required
def game_price(request, group_id):
    """Participants guess each product price; persisted guesses are scored by proximity."""
    group, err = _member_group_or_403(request, group_id)
    if err:
        return err
    lang = _lang(request)
    if request.method == "POST":
        session = get_object_or_404(
            GameSession, pk=request.POST.get("session_id"), group=group, game_type="price",
        )
        _finish_stale(session)
        if request.POST.get("action") == "status":
            previous = session.price_rounds.filter(round=session.current_round - 1).select_related("item").first()
            current = session.price_rounds.filter(round=session.current_round).select_related("item").first()
            return JsonResponse({
                "round": session.current_round, "finished": session.status == "finished",
                "results": _price_results(session, previous) if previous else [],
                "submitted": PriceGuess.objects.filter(session=session, item=current.item, round=current.round).count()
                if current else 0,
                "total": group.members.count(),
            })
        if session.status != "active":
            return JsonResponse({"error": "game_not_active"}, status=409)
        current = session.price_rounds.filter(round=session.current_round).select_related("item").first()
        if current is None:
            return JsonResponse({"error": "no_round"}, status=409)
        try:
            guess = Decimal(request.POST.get("guess", "").replace(",", "."))
        except (InvalidOperation, AttributeError):
            return JsonResponse({"error": "invalid_guess"}, status=400)
        if not guess.is_finite() or guess < 0 or guess > Decimal("99999999.99"):
            return JsonResponse({"error": "invalid_guess"}, status=400)
        if PriceGuess.objects.filter(session=session, item=current.item, user=request.user, round=current.round).exists():
            return JsonResponse({"error": "already_guessed"}, status=409)
        PriceGuess.objects.create(session=session, item=current.item, user=request.user, guess=guess, round=current.round)
        session.last_activity = timezone.now()
        member_count = group.members.count()
        submitted = PriceGuess.objects.filter(session=session, item=current.item, round=current.round).count()
        if submitted >= member_count:
            results = _price_results(session, current)
            session.current_round += 1
            if session.current_round > session.price_rounds.count():
                session.status = "finished"
            session.save(update_fields=["current_round", "status", "last_activity"])
            next_round = session.price_rounds.filter(round=session.current_round).select_related("item").first()
            return JsonResponse({
                "accepted": True, "complete": True, "results": results,
                "finished": session.status == "finished", "round": session.current_round,
                "item": next_round.item.name(lang) if next_round else "",
            })
        session.save(update_fields=["last_activity"])
        return JsonResponse({"accepted": True, "complete": False, "submitted": submitted, "total": member_count})

    session = _active_session(group, "price")
    if not session.price_rounds.exists():
        items = list(PriceItem.objects.all())
        random.shuffle(items)
        for round_number, item in enumerate(items[:PRICE_ROUND_COUNT], 1):
            PriceRound.objects.create(session=session, item=item, round=round_number)
        if not items:
            session.status = "finished"
            session.save(update_fields=["status"])
    current = session.price_rounds.filter(round=session.current_round).select_related("item").first()
    previous_round = session.price_rounds.filter(round=session.current_round - 1).select_related("item").first()
    item_data = None
    if current:
        item_data = {
            "id": current.item_id, "name": current.item.name(lang),
            "emoji": current.item.emoji,
            "image_url": current.item.image_url or f"https://placehold.co/600x400?text={quote(current.item.name(lang))}",
            "round": current.round, "total_rounds": session.price_rounds.count(),
            "submitted": PriceGuess.objects.filter(session=session, item=current.item, round=current.round).count(),
            "already_guessed": PriceGuess.objects.filter(
                session=session, item=current.item, round=current.round, user=request.user,
            ).exists(),
        }
    return render(request, "games/price.html", {
        "group": group, "session": session, "item": item_data,
        "results": _price_results(session, previous_round) if previous_round else [],
        "poll_url": f"/games/session/{session.pk}/poll/",
    })


def _alias_turn(state):
    if timezone.now() - state.turn_started_at >= timedelta(seconds=ALIAS_SECONDS):
        state.active_team = 2 if state.active_team == 1 else 1
        state.turn_started_at = timezone.now()
        state.save(update_fields=["active_team", "turn_started_at"])
    words = WordCard.objects.in_bulk(state.word_ids)
    current_id = state.word_ids[state.word_index % len(state.word_ids)] if state.word_ids else None
    return words.get(current_id)


def _alias_state_json(state, word):
    remaining = max(0, ALIAS_SECONDS - int((timezone.now() - state.turn_started_at).total_seconds()))
    return {
        "team": state.active_team, "team_a_score": state.team_a_score,
        "team_b_score": state.team_b_score, "seconds": remaining,
        "word": word.word_ru if word else "",
    }


@login_required
def game_alias(request, group_id):
    group, err = _member_group_or_403(request, group_id)
    if err:
        return err
    lang = _lang(request)
    session = (
        _session_for_group(request, group, request.POST.get("session_id"), "alias")
        if request.method == "POST" else _active_session(group, "alias")
    )
    if session is None:
        return JsonResponse({"error": "game_not_active"}, status=409)
    state, _ = AliasGameState.objects.get_or_create(
        session=session,
        defaults={
            "turn_started_at": timezone.now(),
            "word_ids": list(WordCard.objects.order_by("?").values_list("id", flat=True)[:50]),
        },
    )
    if request.method == "POST":
        if session.status != "active":
            return JsonResponse({"error": "game_finished"}, status=409)
        if request.POST.get("action") == "restart":
            state.team_a_score = state.team_b_score = 0
            state.active_team = 1
            state.word_index = 0
            state.turn_started_at = timezone.now()
            state.save()
            word = _alias_turn(state)
            data = _alias_state_json(state, word)
            data["word"] = word.word(lang) if word else ""
            return JsonResponse(data)
        turn_expired = timezone.now() - state.turn_started_at >= timedelta(seconds=ALIAS_SECONDS)
        word = _alias_turn(state)
        action = request.POST.get("action")
        if not turn_expired and action in ("correct", "skip"):
            if action == "correct":
                if state.active_team == 1:
                    state.team_a_score += 1
                else:
                    state.team_b_score += 1
            state.word_index += 1
            state.save(update_fields=["team_a_score", "team_b_score", "word_index"])
        elif not turn_expired and action == "end_turn":
            state.active_team = 2 if state.active_team == 1 else 1
            state.turn_started_at = timezone.now()
            state.save(update_fields=["active_team", "turn_started_at"])
        session.last_activity = timezone.now()
        session.save(update_fields=["last_activity"])
        word = _alias_turn(state)
        data = _alias_state_json(state, word)
        data["word"] = word.word(lang) if word else ""
        return JsonResponse(data)
    word = _alias_turn(state)
    data = _alias_state_json(state, word)
    data["word"] = word.word(lang) if word else ""
    return render(request, "games/alias.html", {"group": group, "session": session, "state": data})


@login_required
def game_truthdare(request, group_id):
    group, err = _member_group_or_403(request, group_id)
    if err:
        return err
    session = (
        _session_for_group(request, group, request.POST.get("session_id"), "truthdare")
        if request.method == "POST" else _active_session(group, "truthdare")
    )
    if session is None:
        return JsonResponse({"error": "game_not_active"}, status=409)
    members = list(group.members.select_related("user"))
    turn_user = members[(session.current_round - 1) % len(members)].user if members else request.user
    if request.method == "POST":
        if session.status != "active":
            return JsonResponse({"error": "game_finished"}, status=409)
        if request.user.pk != turn_user.pk:
            return JsonResponse({"error": "not_your_turn", "player": _member_name(turn_user)}, status=403)
        action = request.POST.get("action")
        if action == "draw":
            kind = request.POST.get("kind")
            if kind not in ("truth", "dare"):
                return JsonResponse({"error": "invalid_kind"}, status=400)
            cards = list(DareCard.objects.filter(kind=kind))
            if not cards:
                return JsonResponse({"error": "no_cards"}, status=404)
            card = random.choice(cards)
            turn, _ = TruthDareTurn.objects.update_or_create(
                session=session, round=session.current_round,
                defaults={"user": request.user, "card": card, "kind": kind},
            )
            session.last_activity = timezone.now()
            session.save(update_fields=["last_activity"])
            return JsonResponse({"card": card.text(_lang(request)), "kind": turn.kind, "player": _member_name(turn_user)})
        if action == "next":
            session.current_round += 1
            session.last_activity = timezone.now()
            session.save(update_fields=["current_round", "last_activity"])
            next_user = members[(session.current_round - 1) % len(members)].user if members else request.user
            return JsonResponse({"next_player": _member_name(next_user), "round": session.current_round})
        return JsonResponse({"error": "invalid_action"}, status=400)
    current_turn = TruthDareTurn.objects.filter(session=session, round=session.current_round).select_related("card").first()
    return render(request, "games/truthdare.html", {
        "group": group, "session": session, "player": _member_name(turn_user),
        "current_card": current_turn.card.text(_lang(request)) if current_turn else "",
        "is_turn": request.user.pk == turn_user.pk,
        "poll_url": f"/games/session/{session.pk}/poll/",
    })


def _who_round(session):
    current = session.who_rounds.filter(round=session.current_round).select_related("question").first()
    if current:
        return current
    questions = list(WhoQuestion.objects.exclude(pk__in=session.who_rounds.values_list("question_id", flat=True)))
    if not questions:
        questions = list(WhoQuestion.objects.all())
    if not questions:
        return None
    question = random.choice(questions)
    return WhoRound.objects.create(session=session, question=question, round=session.current_round)


def _who_results(session, round_obj):
    results = list(
        WhoVote.objects.filter(session=session, question=round_obj.question, round=round_obj.round)
        .values("voted_for_id", "voted_for__first_name", "voted_for__username")
        .annotate(votes=Count("id")).order_by("-votes", "voted_for_id")
    )
    highest = results[0]["votes"] if results else 0
    for result in results:
        result["winner"] = result["votes"] == highest
    return results


@login_required
def game_who(request, group_id):
    """Each group participant can cast exactly one non-self vote per round."""
    group, err = _member_group_or_403(request, group_id)
    if err:
        return err
    session = (
        _session_for_group(request, group, request.POST.get("session_id"), "who")
        if request.method == "POST" else _active_session(group, "who")
    )
    if session is None:
        return JsonResponse({"error": "game_not_active"}, status=409)
    members = list(group.members.select_related("user"))
    if request.method == "POST":
        if session.status != "active":
            return JsonResponse({"error": "game_finished"}, status=409)
        try:
            round_number = int(request.POST.get("round", ""))
            target_id = int(request.POST.get("target_id", ""))
        except ValueError:
            return JsonResponse({"error": "invalid_vote"}, status=400)
        if round_number != session.current_round:
            return JsonResponse({"error": "round_changed"}, status=409)
        round_obj = _who_round(session)
        if round_obj is None:
            return JsonResponse({"error": "no_questions"}, status=404)
        member_ids = {member.user_id for member in members}
        if target_id not in member_ids or target_id == request.user.pk:
            return JsonResponse({"error": "invalid_target"}, status=400)
        try:
            with transaction.atomic():
                WhoVote.objects.create(
                    session=session, question=round_obj.question, voter=request.user,
                    voted_for_id=target_id, round=round_number,
                )
        except IntegrityError:
            return JsonResponse({"error": "already_voted"}, status=409)
        results = _who_results(session, round_obj)
        complete = WhoVote.objects.filter(session=session, round=round_number).count() >= len(members)
        session.last_activity = timezone.now()
        if complete:
            session.current_round += 1
            if session.current_round > ROUND_COUNT:
                session.status = "finished"
            session.save(update_fields=["current_round", "status", "last_activity"])
            next_round = _who_round(session) if session.status == "active" else None
        else:
            session.save(update_fields=["last_activity"])
            next_round = None
        return JsonResponse({
            "accepted": True, "complete": complete, "results": results,
            "round": session.current_round,
            "question": next_round.question.text(_lang(request)) if next_round else "",
            "finished": session.status == "finished",
        })
    round_obj = _who_round(session)
    data = [{
        "id": member.user_id, "name": _member_name(member.user),
    } for member in members]
    voted = bool(round_obj and WhoVote.objects.filter(
        session=session, round=session.current_round, voter=request.user,
    ).exists())
    return render(request, "games/who.html", {
        "group": group, "session": session,
        "question": round_obj.question.text(_lang(request)) if round_obj else "",
        "round": session.current_round, "members": data, "voted": voted,
        "poll_url": f"/games/session/{session.pk}/poll/",
    })


@login_required
def session_poll(request, session_id):
    session = get_object_or_404(GameSession, pk=session_id)
    if not session.group.members.filter(user=request.user).exists():
        return JsonResponse({"error": "forbidden"}, status=403)
    _finish_stale(session)
    data = {
        "status": session.status, "round": session.current_round, "game_type": session.game_type,
    }
    if session.game_type == "who" and session.current_round > 1:
        previous = session.who_rounds.filter(round=session.current_round - 1).first()
        if previous:
            rows = [{
                "name": row["voted_for__first_name"] or row["voted_for__username"],
                "username": row["voted_for__username"],
                "votes": row["total"],
            } for row in WhoVote.objects.filter(
                session=session, round=previous.round,
            ).values("voted_for__first_name", "voted_for__username").annotate(
                total=Count("id"),
            ).order_by("-total")]
            highest = rows[0]["votes"] if rows else 0
            data["results"] = [{**row, "winner": row["votes"] == highest} for row in rows]
    return JsonResponse(data)
