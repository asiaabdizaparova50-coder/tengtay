"""Маршруты игр."""
from django.urls import path

from . import views

app_name = "games"

urlpatterns = [
    path("", views.game_catalog, name="catalog"),
    path("roulette/<int:group_id>/", views.game_roulette, name="roulette"),
    path("quiz/<int:group_id>/", views.game_quiz, name="quiz"),
    path("price/<int:group_id>/", views.game_price, name="price"),
    path("alias/<int:group_id>/", views.game_alias, name="alias"),
    path("truthdare/<int:group_id>/", views.game_truthdare, name="truthdare"),
    path("who/<int:group_id>/", views.game_who, name="who"),
    path("session/<int:session_id>/poll/", views.session_poll, name="session_poll"),
]
