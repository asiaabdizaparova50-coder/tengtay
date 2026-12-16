from django.contrib import admin

from .models import (
    GameSession, RouletteSpin, QuizQuestion, QuizResult,
    PriceItem, PriceGuess, WordCard, DareCard, WhoQuestion, WhoVote,
)


@admin.register(GameSession)
class GameSessionAdmin(admin.ModelAdmin):
    list_display = ("game_type", "group", "status", "current_round", "created_at")
    list_filter = ("game_type", "status")


@admin.register(QuizQuestion)
class QuizQuestionAdmin(admin.ModelAdmin):
    list_display = ("text_ru", "correct", "category")
    list_filter = ("category",)


@admin.register(PriceItem)
class PriceItemAdmin(admin.ModelAdmin):
    list_display = ("name_ru", "price", "emoji")


@admin.register(WordCard)
class WordCardAdmin(admin.ModelAdmin):
    list_display = ("word_ru", "hint")


@admin.register(DareCard)
class DareCardAdmin(admin.ModelAdmin):
    list_display = ("kind", "text_ru")
    list_filter = ("kind",)


@admin.register(WhoQuestion)
class WhoQuestionAdmin(admin.ModelAdmin):
    list_display = ("text_ru",)


admin.site.register(RouletteSpin)
admin.site.register(QuizResult)
admin.site.register(PriceGuess)
admin.site.register(WhoVote)
