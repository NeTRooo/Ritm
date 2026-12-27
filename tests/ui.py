"""Сквозная проверка двух клиентов на локальном стенде «Ритм»."""
from argparse import ArgumentParser
from pathlib import Path
from secrets import token_hex

from playwright.sync_api import Browser, Page, expect, sync_playwright


PHONE = {"width": 390, "height": 844}
DESKTOP = {"width": 1366, "height": 920}
TITLE = "Обновить главный экран"
GUEST = "team@example.com"


def login(browser: Browser, url: str, email: str) -> Page:
    page = browser.new_page(viewport=PHONE, locale="ru-RU")
    page.set_default_timeout(10000)
    page.goto(url)
    expect(page).to_have_title("Ритм — управление проектами")
    page.locator("[name=email]").fill(email)
    page.locator("[name=password]").fill("Demo2026!")
    page.locator("form button").click()
    expect(page.locator(".live")).to_be_visible()
    expect(page.locator("h1")).to_be_visible()
    return page


def test_filters(page: Page) -> None:
    page.locator("input[type=search]").fill("главный")
    page.get_by_text("Список", exact=True).click()
    expect(page.locator(".list .card")).to_have_count(1)
    page.get_by_text("Фильтры", exact=True).click()
    page.locator("select[name=priority]").select_option("high")
    page.get_by_text("Применить").click()
    expect(page.locator(".card")).to_have_count(0)
    page.get_by_text("Сбросить").click()
    expect(page.locator(".card")).to_have_count(1)
    page.get_by_text("Доска", exact=True).and_(page.locator(".tabs button")).click()
    print("Поиск, список, фильтры и сброс проверены")


def test_sync(owner: Page, guest: Page, output: Path) -> None:
    owner.locator(".heading .primary").click()
    owner.locator("[name=title]").fill(TITLE)
    owner.locator("[name=description]").fill("Проверить расположение кнопок на телефоне.")
    owner.locator("[name=label]").fill("Дизайн")
    owner.locator("[name=due_date]").fill("2020-01-01")
    owner.locator("[name=assignee_id]").select_option(label="Анна Белова")
    owner.get_by_text("Создать задачу", exact=True).click()
    guest.locator(".bell").click()
    guest.locator(".event-row", has_text="Создана задача").filter(has_text=TITLE).first.click()
    expect(guest.locator("[name=title]")).to_have_value(TITLE)
    delete = guest.get_by_text("Удалить", exact=True)
    expect(delete).to_have_count(0)
    owner.locator(".team").click()
    role = owner.get_by_label("Роль " + GUEST)
    owner.once("dialog", lambda dialog: dialog.accept())
    role.select_option("admin")
    expect(delete).to_be_visible()
    expect(role).to_have_value("admin")
    owner.screenshot(path=output / "roles.png")
    role.select_option("member")
    expect(delete).to_have_count(0)
    owner.keyboard.press("Escape")
    print("Смена роли обновила права открытой карточки")
    test_filters(owner)

    # Участник работает со старым снимком, пока владелец меняет статус.
    guest.locator("[name=description]").fill("Добавить проверку на ширине 390 пикселей.")
    owner.locator(".card", has_text=TITLE).drag_to(owner.locator(".lane").nth(1))
    reload_task = guest.get_by_text("Загрузить новую версию")
    expect(reload_task).to_be_visible()
    expect(guest.get_by_text("Сохранить", exact=True)).to_be_disabled()
    expect(guest.locator("[name=description]")).to_have_value(
        "Добавить проверку на ширине 390 пикселей."
    )
    guest.mouse.move(5, 5)
    guest.screenshot(path=output / "conflict.png")
    reload_task.click()
    expect(guest.locator("[name=status]")).to_have_value("progress")
    print("Перенос, сохранность черновика и загрузка новой версии проверены")

    owner.get_by_text(TITLE, exact=True).click()
    message = "Проверено в двух окнах"
    guest.locator("[name=text]").fill(message)
    guest.locator("[aria-label=Отправить]").click()
    expect(owner.locator("article p", has_text=message)).to_be_visible()
    guest.keyboard.press("Escape")
    owner.locator("select[name=status]").select_option("done")
    owner.get_by_text("Сохранить", exact=True).click()
    guest_task = guest.locator(".lane").nth(3).get_by_text(TITLE, exact=True)
    expect(guest_task).to_be_visible()
    guest.get_by_role("button", name="Активность", exact=True).click()
    guest.get_by_label("Тип события").select_option("comment")
    expect(guest.locator(".event-row")).to_have_count(1)
    guest.locator(".event-row").click()
    expect(guest.locator("article p", has_text=message)).to_be_visible()
    guest.keyboard.press("Escape")
    guest.get_by_role("button", name="Аналитика", exact=True).click()
    expect(guest.locator(".donut strong")).to_have_text("100%")
    expect(guest.locator(".stat-late strong")).to_have_text("0")
    guest.locator(".stat-all").click()
    expect(guest.locator(".event-row")).to_contain_text(TITLE)
    guest.keyboard.press("Escape")
    owner.get_by_text(TITLE, exact=True).click()
    owner.once("dialog", lambda dialog: dialog.accept())
    owner.get_by_text("Удалить", exact=True).click()
    expect(guest.locator(".report-empty")).to_be_visible()
    print("Комментарий, ручная смена статуса и удаление синхронизированы")


def run(browser: Browser, url: str, output: Path) -> None:
    owner = login(browser, url, "demo@example.com")
    guest = login(browser, url, GUEST)
    owner.evaluate("document.fonts.ready")
    owner.screenshot(path=output / "mobile.png")
    project = "Проверка синхронизации " + token_hex(4)
    owner.get_by_role("button", name="Меню", exact=True).click()
    owner.locator('button[title="Новый проект"]').click()
    owner.locator("input[name=name]").fill(project)
    owner.get_by_text("Создать проект", exact=True).click()
    heading = owner.locator("h1")
    expect(heading).to_have_text(project)
    try:
        owner.locator(".team").click()
        owner.locator("input[name=email]").fill(GUEST)
        owner.locator(".pane .primary").click()
        guest.get_by_role("button", name="Меню", exact=True).click()
        guest.locator(".project-list button", has_text=project).click()
        expect(guest.locator("h1")).to_have_text(project)
        expect(guest.locator(".heading .icon")).to_have_count(0)
        owner.keyboard.press("Escape")
        for page in [owner, guest]:
            page.set_viewport_size(DESKTOP)
        test_sync(owner, guest, output)
        for page in [owner, guest]:
            page.set_viewport_size(PHONE)
        owner.locator(".team").click()
        owner.once("dialog", lambda dialog: dialog.accept())
        owner.locator(".person .danger").click()
        expect(guest.locator("h1")).not_to_have_text(project)
        expect(guest.locator(".project-list button", has_text=project)).to_have_count(0)
        print("Добавление и исключение участника проверены")
    finally:
        owner.keyboard.press("Escape")
        # Никогда не подтверждать удаление при смене активного проекта.
        expect(heading).to_have_text(project)
        owner.locator(".heading .icon").click()
        expect(owner.locator("input[name=name]")).to_have_value(project)
        owner.once("dialog", lambda d: d.accept() if project in d.message else d.dismiss())
        owner.locator(".pane .danger").click()
        expect(owner.locator(".project-list button", has_text=project)).to_have_count(0)
        print("Временный проект удалён")


if __name__ == "__main__":
    parser = ArgumentParser()
    parser.add_argument("--url", default="http://localhost:8088/")
    parser.add_argument("--output", type=Path, default=Path(".work"))
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as pw:
        chromium = pw.chromium.launch()
        try:
            run(chromium, args.url, args.output)
        finally:
            chromium.close()
