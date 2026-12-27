-- Схема PostgreSQL из моделей backend/models.py. Приложение создаёт её при первом запуске.
CREATE TABLE account (
    id SERIAL NOT NULL,
    name VARCHAR(64) NOT NULL,
    email VARCHAR(254) NOT NULL,
    password_hash VARCHAR NOT NULL,
    PRIMARY KEY (id),
    UNIQUE (email)
);

CREATE TABLE directory_identity (
    user_id INTEGER PRIMARY KEY REFERENCES account (id) ON DELETE CASCADE,
    subject VARCHAR NOT NULL UNIQUE,
    department VARCHAR(128)
);

CREATE TABLE login (
    digest VARCHAR(64) NOT NULL,
    user_id INTEGER NOT NULL,
    expires_at TIMESTAMP WITH TIME ZONE NOT NULL,
    PRIMARY KEY (digest),
    FOREIGN KEY(user_id) REFERENCES account (id) ON DELETE CASCADE
);

CREATE INDEX ix_login_expires_at ON login (expires_at);

CREATE TABLE project (
    id SERIAL NOT NULL,
    name VARCHAR(80) NOT NULL,
    owner_id INTEGER NOT NULL,
    PRIMARY KEY (id),
    FOREIGN KEY(owner_id) REFERENCES account (id)
);

CREATE TABLE membership (
    is_admin BOOLEAN DEFAULT false NOT NULL,
    project_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    PRIMARY KEY (project_id, user_id),
    FOREIGN KEY(project_id) REFERENCES project (id) ON DELETE CASCADE,
    FOREIGN KEY(user_id) REFERENCES account (id)
);

CREATE INDEX ix_membership_user_id ON membership (user_id);

CREATE TABLE task (
    id SERIAL NOT NULL,
    project_id INTEGER NOT NULL,
    title VARCHAR(160) NOT NULL,
    description VARCHAR NOT NULL,
    status VARCHAR NOT NULL,
    priority VARCHAR NOT NULL,
    assignee_id INTEGER,
    due_date DATE,
    label VARCHAR(30) NOT NULL,
    version INTEGER NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL,
    PRIMARY KEY (id),
    CHECK (status IN ('todo','progress','review','done')),
    CHECK (priority IN ('low','medium','high')),
    CHECK (version > 0),
    FOREIGN KEY(project_id) REFERENCES project (id) ON DELETE CASCADE,
    FOREIGN KEY(assignee_id) REFERENCES account (id)
);

CREATE INDEX ix_task_project_id ON task (project_id);

CREATE TABLE comment (
    id SERIAL NOT NULL,
    task_id INTEGER NOT NULL,
    author_id INTEGER NOT NULL,
    text VARCHAR NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL,
    PRIMARY KEY (id),
    FOREIGN KEY(task_id) REFERENCES task (id) ON DELETE CASCADE,
    FOREIGN KEY(author_id) REFERENCES account (id)
);

CREATE INDEX ix_comment_task_id ON comment (task_id);


CREATE TABLE activity (
    id SERIAL PRIMARY KEY,
    project_id INTEGER NOT NULL REFERENCES project(id) ON DELETE CASCADE,
    actor_id INTEGER NOT NULL REFERENCES account(id),
    actor_name VARCHAR NOT NULL,
    kind VARCHAR NOT NULL,
    summary VARCHAR NOT NULL,
    detail VARCHAR NOT NULL,
    task_id INTEGER REFERENCES task(id) ON DELETE SET NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL
);
CREATE INDEX ix_activity_project_id ON activity(project_id);

CREATE TABLE notification (
    id SERIAL PRIMARY KEY,
    project_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    activity_id INTEGER NOT NULL REFERENCES activity(id) ON DELETE CASCADE,
    is_read BOOLEAN NOT NULL,
    FOREIGN KEY(project_id, user_id) REFERENCES membership(project_id, user_id) ON DELETE CASCADE
);
CREATE INDEX ix_notification_inbox ON notification(user_id,id);
