"""Демонстрационные данные для локального стенда. Запускать после старта API."""

from datetime import date, timedelta
from secrets import token_urlsafe

from sqlmodel import Session, select

from .auth import hasher
from .models import Account, Comment, Membership, Project, Task, engine

# Название, метка, приоритет, исполнитель, дней до срока, описание
cards = [
    (
        "Собрать обратную связь от тестировщиков",
        "Аналитика",
        "high",
        1,
        1,
        "Сгруппировать отзывы по экранам и оценить, сколько человек сталкивается с каждой проблемой.",
    ),
    (
        "Подготовить иллюстрации для онбординга",
        "Дизайн",
        "medium",
        3,
        5,
        "Нужны три иллюстрации для приветственных экранов и версии для тёмной темы.",
    ),
    (
        "Составить план публикаций",
        "Маркетинг",
        "low",
        None,
        7,
        "Выбрать площадки и согласовать даты публикации материалов о запуске.",
    ),
    (
        "Обновить главный экран",
        "Дизайн",
        "high",
        0,
        0,
        "Поднять блок последних действий выше и проверить расположение кнопки на небольших экранах.",
    ),
    (
        "Настроить push-уведомления",
        "Разработка",
        "medium",
        2,
        3,
        "Добавить запрос разрешения при первом входе и переход к задаче по нажатию на уведомление.",
    ),
    (
        "Подготовить тексты для магазина",
        "Маркетинг",
        "medium",
        1,
        4,
        "Согласовать краткое описание, список функций и подписи к скриншотам.",
    ),
    (
        "Проверить авторизацию по почте",
        "Разработка",
        "high",
        2,
        1,
        "Проверить вход по ссылке, повторное открытие и обработку истёкшего кода.",
    ),
    (
        "Согласовать набор иконок",
        "Дизайн",
        "low",
        3,
        2,
        "Проверить читаемость навигации и экспортировать финальный набор.",
    ),
    (
        "Описать события аналитики",
        "Аналитика",
        "medium",
        1,
        -2,
        "Добавить в таблицу названия событий, параметры и примеры отправки.",
    ),
    (
        "Сверстать экран профиля",
        "Разработка",
        "high",
        0,
        -1,
        "Добавить редактирование имени и загрузку фотографии пользователя.",
    ),
]


def seed():
    with Session(engine) as db:
        emails = [
            "demo@example.com",
            "team@example.com",
            "max@example.com",
            "daria@example.com",
        ]
        if db.exec(select(Account).where(Account.email.in_(emails))).first():
            print("Демонстрационные адреса уже заняты. Данные не изменены.")
            return
        names = ["Дмитрий Яблоновский", "Анна Белова", "Максим Орлов", "Дарья Ким"]
        users = [
            Account(
                name=name,
                email=email,
                password_hash=hasher.hash("Demo2026!" if i < 2 else token_urlsafe()),
            )
            for i, (name, email) in enumerate(zip(names, emails))
        ]
        db.add_all(users)
        db.flush()
        projects = [
            Project(owner_id=users[0].id, name=name)
            for name in ("Запуск мобильного приложения", "Личный кабинет", "Дизайн-система")
        ]
        db.add_all(projects)
        db.flush()
        for project in projects:
            for user in users:
                db.add(Membership(project_id=project.id, user_id=user.id))
        tasks = []
        statuses = ["todo"] * 3 + ["progress"] * 3 + ["review"] * 2 + ["done"] * 2
        for status, (title, label, priority, assignee, offset, description) in zip(
            statuses, cards
        ):
            tasks.append(
                Task(
                    project_id=projects[0].id,
                    title=title,
                    description=description,
                    label=label,
                    priority=priority,
                    status=status,
                    assignee_id=users[assignee].id if assignee is not None else None,
                    due_date=date.today() + timedelta(days=offset),
                )
            )
        tasks.extend(
            [
                Task(
                    project_id=projects[1].id,
                    title="Проверить смену пароля",
                    label="Разработка",
                ),
                Task(project_id=projects[2].id, title="Обновить палитру", label="Дизайн"),
            ]
        )
        db.add_all(tasks)
        db.flush()
        for task, author, message in [
            (0, 0, "Давайте отдельно отметим ошибки, которые мешают завершить регистрацию."),
            (0, 1, "Добавила колонку для блокирующих проблем. Завтра пришлю сводку."),
            (1, 3, "Начну с варианта для светлой темы."),
            (3, 1, "Проверим на ширине 360 пикселей?"),
            (3, 0, "Да, добавлю этот размер в макеты."),
            (4, 2, "Отправка на тестовое устройство уже работает."),
            (6, 0, "Повторный вход по той же ссылке заблокирован."),
            (9, 3, "Проверила отступы, всё совпадает с макетом."),
        ]:
            db.add(Comment(task_id=tasks[task].id, author_id=users[author].id, text=message))
        db.commit()
        print("Созданы три проекта. Вход для демонстрации: demo@example.com и team@example.com")


if __name__ == "__main__":
    seed()
