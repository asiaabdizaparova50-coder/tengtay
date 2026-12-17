"""Модели игр: сессии, рулетка, викторина, угадай цену, карточки, «Кто самый...?»."""
from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _

GAME_TYPES = [
    ("roulette", _("Кто платит?")),
    ("quiz", _("Викторина")),
    ("price", _("Угадай цену")),
    ("alias", _("Alias")),
    ("truthdare", _("Truth or Dare")),
    ("who", _("Кто самый...?")),
]


class GameSession(models.Model):
    """Игровая сессия в группе."""
    STATUS_CHOICES = [("waiting", _("Ожидание")), ("active", _("Активна")), ("finished", _("Завершена"))]
    group = models.ForeignKey("expenses.Group", on_delete=models.CASCADE, related_name="game_sessions")
    game_type = models.CharField(max_length=20, choices=GAME_TYPES)
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default="waiting")
    current_round = models.IntegerField(default=0)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    created_at = models.DateTimeField(auto_now_add=True)
    last_activity = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.get_game_type_display()} ({self.group})"


class QuizRound(models.Model):
    """A question in a participant's fixed, timed quiz."""
    session = models.ForeignKey(GameSession, on_delete=models.CASCADE, related_name="quiz_rounds")
    question = models.ForeignKey("QuizQuestion", on_delete=models.CASCADE)
    position = models.PositiveSmallIntegerField()
    started_at = models.DateTimeField()

    class Meta:
        ordering = ["position"]
        constraints = [
            models.UniqueConstraint(fields=["session", "position"], name="unique_quiz_position"),
            models.UniqueConstraint(fields=["session", "question"], name="unique_quiz_question"),
        ]


class QuizAnswer(models.Model):
    """A single answer to a question in a quiz."""
    session = models.ForeignKey(GameSession, on_delete=models.CASCADE, related_name="quiz_answers")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    question = models.ForeignKey("QuizQuestion", on_delete=models.CASCADE)
    answer = models.CharField(max_length=1, choices=[("a", "A"), ("b", "B"), ("c", "C"), ("d", "D")], blank=True)
    correct = models.BooleanField(default=False)
    answered_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["session", "user", "question"], name="unique_quiz_answer"),
        ]


class RouletteSpin(models.Model):
    """Результат вращения колеса «Кто платит?»."""
    group = models.ForeignKey("expenses.Group", on_delete=models.CASCADE, related_name="roulette_spins")
    chosen_user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    created_at = models.DateTimeField(auto_now_add=True)


class QuizQuestion(models.Model):
    """Вопрос викторины на трёх языках."""
    text_ky = models.CharField(max_length=300)
    text_ru = models.CharField(max_length=300)
    text_en = models.CharField(max_length=300)
    option_a = models.CharField(max_length=200)
    option_b = models.CharField(max_length=200)
    option_c = models.CharField(max_length=200)
    option_d = models.CharField(max_length=200)
    option_a_ky = models.CharField(max_length=200, blank=True)
    option_a_ru = models.CharField(max_length=200, blank=True)
    option_a_en = models.CharField(max_length=200, blank=True)
    option_b_ky = models.CharField(max_length=200, blank=True)
    option_b_ru = models.CharField(max_length=200, blank=True)
    option_b_en = models.CharField(max_length=200, blank=True)
    option_c_ky = models.CharField(max_length=200, blank=True)
    option_c_ru = models.CharField(max_length=200, blank=True)
    option_c_en = models.CharField(max_length=200, blank=True)
    option_d_ky = models.CharField(max_length=200, blank=True)
    option_d_ru = models.CharField(max_length=200, blank=True)
    option_d_en = models.CharField(max_length=200, blank=True)
    correct = models.CharField(max_length=1, choices=[("a", "A"), ("b", "B"), ("c", "C"), ("d", "D")])
    category = models.CharField(max_length=50, blank=True)

    def text(self, lang):
        return getattr(self, f"text_{lang}", None) or self.text_ru

    def option(self, key, lang):
        localized = getattr(self, f"option_{key}_{lang}", None)
        if localized:
            return localized
        return getattr(self, f"option_{key}")


class QuizResult(models.Model):
    """Результат викторины."""
    session = models.ForeignKey(GameSession, on_delete=models.CASCADE, related_name="quiz_results")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    score = models.IntegerField(default=0)
    total = models.IntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["session", "user"], name="unique_quiz_result"),
        ]


class PriceItem(models.Model):
    """Товар для игры «Угадай цену»."""
    name_ky = models.CharField(max_length=120)
    name_ru = models.CharField(max_length=120)
    name_en = models.CharField(max_length=120)
    price = models.DecimalField(max_digits=10, decimal_places=2)
    emoji = models.CharField(max_length=8, default="🛒")
    image_url = models.URLField(blank=True)

    def name(self, lang):
        return getattr(self, f"name_{lang}", None) or self.name_ru


class PriceGuess(models.Model):
    """Догадка цены."""
    session = models.ForeignKey(GameSession, on_delete=models.CASCADE, related_name="price_guesses")
    item = models.ForeignKey(PriceItem, on_delete=models.CASCADE)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    guess = models.DecimalField(max_digits=10, decimal_places=2)
    round = models.IntegerField(default=1)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["session", "item", "user", "round"], name="unique_price_guess"),
        ]


class PriceRound(models.Model):
    """Item assignment for a shared price-guessing game."""
    session = models.ForeignKey(GameSession, on_delete=models.CASCADE, related_name="price_rounds")
    item = models.ForeignKey(PriceItem, on_delete=models.CASCADE)
    round = models.PositiveSmallIntegerField()

    class Meta:
        ordering = ["round"]
        constraints = [
            models.UniqueConstraint(fields=["session", "round"], name="unique_price_round"),
        ]


class AliasGameState(models.Model):
    """Shared Alias scores and timed team turn."""
    session = models.OneToOneField(GameSession, on_delete=models.CASCADE, related_name="alias_state")
    team_a_score = models.PositiveIntegerField(default=0)
    team_b_score = models.PositiveIntegerField(default=0)
    active_team = models.PositiveSmallIntegerField(default=1)
    turn_started_at = models.DateTimeField()
    word_ids = models.JSONField(default=list)
    word_index = models.PositiveIntegerField(default=0)


class TruthDareTurn(models.Model):
    """The card drawn for a particular player's turn."""
    session = models.ForeignKey(GameSession, on_delete=models.CASCADE, related_name="truthdare_turns")
    round = models.PositiveIntegerField()
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    card = models.ForeignKey("DareCard", on_delete=models.CASCADE)
    kind = models.CharField(max_length=10, choices=[("truth", "Truth"), ("dare", "Dare")])

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["session", "round"], name="unique_truthdare_turn"),
        ]


class WordCard(models.Model):
    """Слово для Alias."""
    word_ky = models.CharField(max_length=60)
    word_ru = models.CharField(max_length=60)
    word_en = models.CharField(max_length=60)
    hint = models.CharField(max_length=120, blank=True)

    def word(self, lang):
        return getattr(self, f"word_{lang}", None) or self.word_ru


class DareCard(models.Model):
    """Карточка Truth or Dare."""
    KIND_CHOICES = [("truth", _("Правда")), ("dare", _("Действие"))]
    kind = models.CharField(max_length=10, choices=KIND_CHOICES)
    text_ky = models.CharField(max_length=300)
    text_ru = models.CharField(max_length=300)
    text_en = models.CharField(max_length=300)

    def text(self, lang):
        return getattr(self, f"text_{lang}", None) or self.text_ru


class WhoQuestion(models.Model):
    """Вопрос «Кто самый...?»."""
    text_ky = models.CharField(max_length=200)
    text_ru = models.CharField(max_length=200)
    text_en = models.CharField(max_length=200)

    def text(self, lang):
        return getattr(self, f"text_{lang}", None) or self.text_ru


class WhoVote(models.Model):
    """Голос в «Кто самый...?»."""
    session = models.ForeignKey(GameSession, on_delete=models.CASCADE, related_name="who_votes")
    question = models.ForeignKey(WhoQuestion, on_delete=models.CASCADE)
    voter = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="who_votes")
    voted_for = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="who_votes_received")
    round = models.IntegerField(default=1)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["session", "voter", "round"], name="unique_who_vote_per_round"),
        ]


class WhoRound(models.Model):
    """Question assigned to each round of a shared voting game."""
    session = models.ForeignKey(GameSession, on_delete=models.CASCADE, related_name="who_rounds")
    question = models.ForeignKey(WhoQuestion, on_delete=models.CASCADE)
    round = models.PositiveSmallIntegerField()

    class Meta:
        ordering = ["round"]
        constraints = [
            models.UniqueConstraint(fields=["session", "round"], name="unique_who_round"),
        ]
