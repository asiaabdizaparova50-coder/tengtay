"""Команда seed_games: наполняет игровой контент на трёх языках."""
from decimal import Decimal
from urllib.parse import quote

from django.core.management.base import BaseCommand

from apps.games.models import QuizQuestion, PriceItem, WordCard, DareCard, WhoQuestion


class Command(BaseCommand):
    help = "Наполняет игровой контент (викторина, слова, карточки, «Кто самый...?»)"

    def handle(self, *args, **options):
        self._seed_quiz()
        self._seed_words()
        self._seed_dare()
        self._seed_who()
        self._seed_prices()
        self.stdout.write(self.style.SUCCESS("Игровой контент добавлен"))

    def _seed_quiz(self):
        if QuizQuestion.objects.exists():
            return
        data = [
            ("Кыргызстандын борбору кайсы шаар?", "Какой город — столица Кыргызстана?", "What is the capital of Kyrgyzstan?", "Бишкек", "Ош", "Талас", "Нарын", "a"),
            ("2 + 2 * 2 канча болот?", "Сколько будет 2 + 2 * 2?", "What is 2 + 2 * 2?", "6", "8", "4", "10", "a"),
            ("Күндүн түсү кандай?", "Какого цвета солнце?", "What color is the sun?", "Сары", "Көк", "Жашыл", "Кара", "a"),
            ("Бир жылда канча ай бар?", "Сколько месяцев в году?", "How many months in a year?", "12", "10", "11", "13", "a"),
            ("Суунун формуласы?", "Формула воды?", "Formula of water?", "H2O", "CO2", "O2", "NaCl", "a"),
            ("Эң чоң океан?", "Самый большой океан?", "Largest ocean?", "Тынч", "Атлантика", "Инди", "Түндүк", "a"),
            ("Кыргызстанда канча облус бар?", "Сколько областей в Кыргызстане?", "How many regions in Kyrgyzstan?", "7", "5", "9", "6", "a"),
            ("Эң ылдам жаныбар?", "Самое быстрое животное?", "Fastest animal?", "Гепард", "Жолборс", "Ат", "Бүркүт", "a"),
            ("Бир саатта канча мүнөт?", "Сколько минут в часе?", "How many minutes in an hour?", "60", "30", "90", "100", "a"),
            ("Күн системасындагы эң чоң планета?", "Самая большая планета Солнечной системы?", "Largest planet in the Solar System?", "Юпитер", "Марс", "Жер", "Венера", "a"),
            ("Кыргызстандын валютасы?", "Валюта Кыргызстана?", "Currency of Kyrgyzstan?", "Сом", "Рубль", "Тенге", "Доллар", "a"),
            ("Эң бийик тоо системасы?", "Самая высокая горная система?", "Highest mountain range?", "Гималаи", "Тянь-Шань", "Альпы", "Анды", "a"),
            ("Бир жумада канча күн?", "Сколько дней в неделе?", "How many days in a week?", "7", "5", "6", "8", "a"),
            ("Суу 100°C да эмне болот?", "Что происходит с водой при 100°C?", "What happens to water at 100°C?", "Кайнайт", "Тоңот", "Бууланат", "Эрип кетет", "a"),
            ("Кыргызстандын эң чоң көлү?", "Самое большое озеро Кыргызстана?", "Largest lake in Kyrgyzstan?", "Ысык-Көл", "Сон-Көл", "Чатыр-Көл", "Токтогул", "a"),
        ]
        for ky, ru, en, a, b, c, d, correct in data:
            QuizQuestion.objects.create(text_ky=ky, text_ru=ru, text_en=en,
                                        option_a=a, option_b=b, option_c=c, option_d=d, correct=correct)

    def _seed_words(self):
        if WordCard.objects.exists():
            return
        words = [
            ("Күн", "Sun", "Sun", "Асмандагы жарык"),
            ("Үй", "Дом", "House", "Жашаган жер"),
            ("Суу", "Вода", "Water", "Ичилет"),
            ("Тоо", "Гора", "Mountain", "Бийик"),
            ("Гүл", "Цветок", "Flower", "Жыттуу"),
            ("Китеп", "Книга", "Book", "Окулат"),
            ("Ат", "Лошадь", "Horse", "Минет"),
            ("Дарыя", "Река", "River", "Агат"),
            ("Жылдыз", "Звезда", "Star", "Түнкү"),
            ("Мектеп", "Школа", "School", "Окуу жайы"),
            ("Дос", "Друг", "Friend", "Жакын адам"),
            ("Тамак", "Еда", "Food", "Жейт"),
            ("Шаар", "Город", "City", "Чоң"),
            ("Жол", "Дорога", "Road", "Басат"),
            ("Гүлдөө", "Цветение", "Blossom", "Жазда"),
            ("Кар", "Снег", "Snow", "Ак"),
            ("Жамгыр", "Дождь", "Rain", "Тамчылайт"),
            ("Шамал", "Ветер", "Wind", "Согот"),
            ("Куш", "Птица", "Bird", "Учат"),
            ("Балык", "Рыба", "Fish", "Сууда"),
        ]
        for ky, ru, en, hint in words:
            WordCard.objects.create(word_ky=ky, word_ru=ru, word_en=en, hint=hint)

    def _seed_dare(self):
        if DareCard.objects.exists():
            return
        truths = [
            ("Эң уяттуу кылганың?", "Самый неловкий твой поступок?", "Your most embarrassing moment?"),
            ("Эң чоң коркунучуң?", "Твой самый большой страх?", "Your biggest fear?"),
            ("Акыркы жолу качан жылмайдың?", "Когда ты последний раз улыбался?", "When did you last smile?"),
            ("Эң жакшы көргөн тамагың?", "Твоё любимое блюдо?", "Your favorite food?"),
            ("Эң чоң кыялың?", "Твоя большая мечта?", "Your biggest dream?"),
            ("Кимге сыр айтасың?", "Кому доверяешь секреты?", "Who do you trust with secrets?"),
            ("Эң жаман адат?", "Твоя худшая привычка?", "Your worst habit?"),
            ("Эң бактылуу күнүң?", "Твой самый счастливый день?", "Your happiest day?"),
            ("Кимди такыр түшүнбөйсүң?", "Кого ты не понимаешь?", "Who don't you understand?"),
            ("Эң акыркы жолу ыйлаганың?", "Когда ты последний раз плакал?", "When did you last cry?"),
        ]
        dares = [
            ("10 жолу секир", "Прыгни 10 раз", "Jump 10 times"),
            ("Бир ыр ырда", "Спой песню", "Sing a song"),
            ("Эң жакын адамыңа жазы", "Напиши близкому человеку", "Text someone close"),
            ("20 секунд бийле", "Танцуй 20 секунд", "Dance for 20 seconds"),
            ("Акцент менен сүйлө", "Говори с акцентом", "Speak with an accent"),
            ("Бирөөнү макта", "Сделай кому-то комплимент", "Compliment someone"),
            ("Эң сүйүктүү ырыңды айт", "Назови любимую песню", "Name your favorite song"),
            ("5 жолу отур-тур", "Присядь 5 раз", "Do 5 squats"),
            ("Бирөөнүн үнүн окшоштур", "Спародьируй кого-то", "Imitate someone"),
            ("Көздү жумуп 30 секунд тур", "Постой с закрытыми глазами 30 сек", "Stand with eyes closed 30s"),
        ]
        for ky, ru, en in truths:
            DareCard.objects.create(kind="truth", text_ky=ky, text_ru=ru, text_en=en)
        for ky, ru, en in dares:
            DareCard.objects.create(kind="dare", text_ky=ky, text_ru=ru, text_en=en)

    def _seed_who(self):
        if WhoQuestion.objects.exists():
            return
        data = [
            ("Ким эң көп уктайт?", "Кто больше всех спит?", "Who sleeps the most?"),
            ("Ким эң көп тамак жейт?", "Кто больше всех ест?", "Who eats the most?"),
            ("Ким эң кечигет?", "Кто всегда опаздывает?", "Who is always late?"),
            ("Ким эң акылдуу?", "Кто самый умный?", "Who is the smartest?"),
            ("Ким эң көп күлөт?", "Кто больше всех смеётся?", "Who laughs the most?"),
            ("Ким эң жакшы дос?", "Кто лучший друг?", "Who is the best friend?"),
            ("Ким эң көп сүйлөйт?", "Кто больше всех говорит?", "Who talks the most?"),
            ("Ким эң спорттук?", "Кто самый спортивный?", "Who is the most athletic?"),
            ("Ким эң көп саякаттайт?", "Кто больше всех путешествует?", "Who travels the most?"),
            ("Ким эң боорукер?", "Кто самый добрый?", "Who is the kindest?"),
        ]
        for ky, ru, en in data:
            WhoQuestion.objects.create(text_ky=ky, text_ru=ru, text_en=en)

    def _seed_prices(self):
        existing = list(PriceItem.objects.all())
        if existing:
            photos = {
                "Bread": "photo-1509440159596-0249088772ff",
                "Milk": "photo-1563636619-e9143da7973b",
                "Apple": "photo-1560806887-1e4cd0b6cbd6",
                "Taxi": "photo-1549317661-bd32c8ce0db2",
                "Coffee": "photo-1509042239860-f550ce710b93",
                "Pizza": "photo-1513104890138-7c749659a591",
                "Cinema": "photo-1489599849927-2ee91cede3ba",
                "Book": "photo-1544947950-fa07a98d237f",
                "T-shirt": "photo-1521572163474-6864f9cf17ab",
                "Phone": "photo-1511707171634-5f897ff02aa9",
            }
            for item in existing:
                if not item.image_url:
                    photo = photos.get(item.name_en)
                    item.image_url = (
                        f"https://images.unsplash.com/{photo}?auto=format&fit=crop&w=800&q=80"
                        if photo else f"https://placehold.co/600x400?text={quote(item.name_en)}"
                    )
                    item.save(update_fields=["image_url"])
            return
        data = [
            ("Нан", "Хлеб", "Bread", "25", "🍞", "photo-1509440159596-0249088772ff"),
            ("Сүт", "Молоко", "Milk", "60", "🥛", "photo-1563636619-e9143da7973b"),
            ("Алма", "Яблоко", "Apple", "30", "🍎", "photo-1560806887-1e4cd0b6cbd6"),
            ("Такси", "Такси", "Taxi", "150", "🚕", "photo-1549317661-bd32c8ce0db2"),
            ("Кофе", "Кофе", "Coffee", "120", "☕", "photo-1509042239860-f550ce710b93"),
            ("Пицца", "Пицца", "Pizza", "450", "🍕", "photo-1513104890138-7c749659a591"),
            ("Кино", "Кино", "Cinema", "300", "🎬", "photo-1489599849927-2ee91cede3ba"),
            ("Китеп", "Книга", "Book", "500", "📚", "photo-1544947950-fa07a98d237f"),
            ("Футболка", "Футболка", "T-shirt", "800", "👕", "photo-1521572163474-6864f9cf17ab"),
            ("Телефон", "Телефон", "Phone", "25000", "📱", "photo-1511707171634-5f897ff02aa9"),
        ]
        for ky, ru, en, price, emoji, photo in data:
            PriceItem.objects.create(name_ky=ky, name_ru=ru, name_en=en,
                                     price=Decimal(price), emoji=emoji,
                                     image_url=f"https://images.unsplash.com/{photo}?auto=format&fit=crop&w=800&q=80")
