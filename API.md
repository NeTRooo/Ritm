# HTTP и WebSocket API «Ритм»

Запросы к тому же источнику, JSON, префикс /api, сессия в HttpOnly cookie. При ошибке {"detail":"текст на русском"}. Все id целые.

- POST /register {name,email,password} → User {id,name,email}, вход автоматически. Имя 1–64, пароль 8–128.
- POST /login {email,password} → User
- POST /logout → {ok:true}
- GET /me → User или 401
- GET /projects → Project[] в порядке создания. Project {id,name,owner_id}
- POST /projects {name} → Project, имя 1–80
- PATCH /projects/{id} {name} → Project (владелец)
- DELETE /projects/{id} → {ok:true} (владелец)
- GET /projects/{id} → {project:Project,members:Member[],tasks:Task[],comments:Comment[]}, в порядке id
- POST /projects/{id}/members {email,role?} → Member. Владелец назначает admin или member, администратор добавляет только member. По умолчанию member.
- DELETE /projects/{id}/members/{user_id} → {ok:true} (владелец исключает, задачи остаются без исполнителя)
- POST /projects/{id}/tasks {title,description?,status?,priority?,assignee_id?,due_date?,label?} → Task
- PATCH /tasks/{id} {version, ...любые поля как при создании} → Task, при устаревшей версии 409
- DELETE /tasks/{id}?version=1 → {ok:true} (владелец или администратор)
- POST /tasks/{id}/comments {text} → Comment {id,task_id,author_id,author_name,text,created_at}. Текст 1–2000.
- WS /api/ws после входа, подписка на все свои проекты. При подключении {"type":"ready"}, после любых изменений включая собственные {"type":"changed","project_id":1}. Заново запросить проекты и актуальную доску. При переподключении также обновить данные.

Task {id,project_id,title,description,status,priority,assignee_id,due_date,label,version,created_at}. title 1–160, description до 5000 (по умолчанию ""), status "todo" (по умолчанию) | "progress" | "review" | "done", priority "low" | "medium" (по умолчанию) | "high", assignee_id число или null, due_date YYYY-MM-DD или null, label до 30 символов (по умолчанию ""), version число от 1, created_at в ISO UTC.

Демонстрационные учётные записи demo@example.com и team@example.com с паролем Demo2026! создаются командой docker compose exec app python -m backend.seed. Порт приложения 8088.

## Роли в проекте

Member содержит поля User и role (owner, admin или member). Владелец определяется по project.owner_id. Роль действует только в выбранном проекте.

PATCH /api/projects/{id}/members/{user_id} с телом `{"role":"admin"}` или `{"role":"member"}` возвращает новую роль. Запрос доступен только владельцу для другого участника. Изменения рассылаются через WebSocket. Повторный вход не нужен.

Все участники могут создавать, редактировать и обсуждать задачи. Удалять их могут только owner и admin. Исключать участников, менять роли и настройки проекта может только owner.

## Авторизация через каталог

- GET /api/auth/options → {ldap:boolean,registration:boolean}. Параметры подключения не раскрываются.
- POST /api/login/ldap {login,password} → User и cookie sid. Прежнее поле email принимается вместо login. Почта профиля приходит из каталога. В объектах Member поле department содержит отдел либо null. Ответы при отказе — 401 для неверных данных, 404 для выключенного входа, 409 при конфликте профилей, 503 при недоступности каталога.
- POST /api/register возвращает 403, если ALLOW_REGISTRATION=0. Вход в существующую локальную запись по-прежнему доступен через POST /api/login.

## Журнал активности

GET /api/projects/{id}/activity возвращает items от новых событий к старым и before для следующей страницы. Фильтр kind принимает task, comment, team или project. По умолчанию limit равен 30, максимум 100. История доступна членам проекта с момента установки обновления. Удаление задачи сохраняет события без ссылки на неё. При удалении проекта удаляется журнал.

## Персональные уведомления

- GET /api/notifications возвращает items, unread и before. Параметры limit (1–100), before и unread_only управляют выборкой. Счётчик unread учитывает все доступные проекты.
- POST /api/notifications/read?id=42 отмечает своё уведомление. Вариант ?through=42 отмечает все свои записи до указанного номера включительно. Сеансы пользователя получают событие inbox.
- GET /api/notifications/deadlines?today=2026-12-27 возвращает незавершённые задачи пользователя со сроком не позднее следующего дня. Отметки прочтения на них не влияют.
